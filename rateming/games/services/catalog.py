from django.utils.dateparse import parse_date

from games.models import Game
from games.services.rawg import RawgAPIError


def save_rawg_game(data):
    game_id = data.get('id')
    title = data.get('name')
    if not isinstance(game_id, int) or not isinstance(title, str):
        raise RawgAPIError(detail='RAWG returned incomplete game details.')

    metacritic = data.get('metacritic')
    if not isinstance(metacritic, int) or not 0 <= metacritic <= 32767:
        metacritic = None
    genres = data.get('genres')
    platforms = data.get('platforms')
    if not isinstance(genres, list):
        genres = []
    if not isinstance(platforms, list):
        platforms = []

    defaults = {
        'title': title,
        'background_image': data.get('background_image') or '',
        'released': parse_date(data.get('released') or ''),
        'metacritic': metacritic,
        'genres': [
            item['name']
            for item in genres
            if isinstance(item, dict) and isinstance(item.get('name'), str)
        ],
        'platforms': [
            item['platform']['name']
            for item in platforms
            if isinstance(item, dict)
            and isinstance(item.get('platform'), dict)
            and isinstance(item['platform'].get('name'), str)
        ],
    }
    slug = data.get('slug')
    if isinstance(slug, str) and slug:
        defaults['slug'] = slug

    game, _ = Game.objects.update_or_create(
        external_id=game_id,
        defaults=defaults,
    )
    return game
