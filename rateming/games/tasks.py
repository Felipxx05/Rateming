import math
from datetime import timedelta

from celery import shared_task
from django.core.cache import cache
from django.utils import timezone

from games.models import Game
from games.services.catalog import save_rawg_game
from games.services.rawg import RawgAPIError, fetch_rawg

RAWG_PAGE_SIZE = 40
RAWG_METADATA_BATCH_SIZE = 5
RAWG_METADATA_CURSOR_KEY = 'rawg:metadata:cursor'


@shared_task(
    autoretry_for=(RawgAPIError,),
    retry_backoff=True,
    retry_kwargs={'max_retries': 5},
)
def sync_recent_rawg_releases():
    today = timezone.localdate()
    dates = f'{today - timedelta(days=1)},{today}'
    first_page = fetch_rawg(
        'games',
        dates=dates,
        page=1,
        page_size=RAWG_PAGE_SIZE,
    )
    count = first_page.get('count')
    results = first_page.get('results')
    if not isinstance(count, int) or not isinstance(results, list):
        raise RawgAPIError(detail='RAWG returned invalid game search results.')

    total_pages = math.ceil(count / RAWG_PAGE_SIZE)
    synced = 0
    for game_data in results:
        if not isinstance(game_data, dict):
            raise RawgAPIError(detail='RAWG returned invalid game search results.')
        save_rawg_game(game_data)
        synced += 1

    for page in range(2, total_pages + 1):
        response = fetch_rawg(
            'games',
            dates=dates,
            page=page,
            page_size=RAWG_PAGE_SIZE,
        )
        results = response.get('results')
        if not isinstance(results, list):
            raise RawgAPIError(detail='RAWG returned invalid game search results.')
        for game_data in results:
            if not isinstance(game_data, dict):
                raise RawgAPIError(detail='RAWG returned invalid game search results.')
            save_rawg_game(game_data)
            synced += 1

    return {'synced': synced, 'date_range': dates}


@shared_task(
    autoretry_for=(RawgAPIError,),
    retry_backoff=True,
    retry_kwargs={'max_retries': 5},
)
def refresh_catalog_game_metadata():
    last_id = cache.get(RAWG_METADATA_CURSOR_KEY, 0)
    games = list(
        Game.objects.filter(pk__gt=last_id)
        .order_by('pk')
        .values_list('pk', 'external_id')[:RAWG_METADATA_BATCH_SIZE]
    )
    if not games:
        games = list(
            Game.objects.order_by('pk')
            .values_list('pk', 'external_id')[:RAWG_METADATA_BATCH_SIZE]
        )
    if not games:
        return {'refreshed': 0}

    for database_id, external_id in games:
        data = fetch_rawg(f'games/{external_id}')
        save_rawg_game(data)
        cache.set(RAWG_METADATA_CURSOR_KEY, database_id, timeout=None)

    return {'refreshed': len(games)}
