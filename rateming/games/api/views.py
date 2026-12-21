import hashlib
import json

from django.core.cache import cache
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from games.services.catalog import save_rawg_game
from games.services.rawg import RawgAPIError, fetch_rawg


GAME_SEARCH_CACHE_TIMEOUT = 60 * 60 * 24


class GameSearchView(APIView):
    @swagger_auto_schema(
        manual_parameters=[
            openapi.Parameter(
                'search',
                openapi.IN_QUERY,
                description='Game title or phrase to search for.',
                type=openapi.TYPE_STRING,
            ),
            openapi.Parameter(
                'page',
                openapi.IN_QUERY,
                description='RAWG results page (starts at 1).',
                type=openapi.TYPE_INTEGER,
                default=1,
            ),
            openapi.Parameter(
                'page_size',
                openapi.IN_QUERY,
                description='Results per page (1 to 40).',
                type=openapi.TYPE_INTEGER,
            ),
        ],
        responses={
            200: openapi.Response(
                'Paginated search results from RAWG.',
                examples={
                    'application/json': {
                        'count': 1,
                        'next': None,
                        'previous': None,
                        'results': [
                            {
                                'id': 12345,
                                'name': 'Example Game',
                                'background_image': 'https://example.com/game.jpg',
                                'released': '2025-01-15',
                                'metacritic': 82,
                            }
                        ],
                    }
                },
            )
        },
    )
    def get(self, request):
        params = {}
        search = request.query_params.get('search', '').strip()
        if search:
            params['search'] = search

        page = request.query_params.get('page', '1')
        try:
            page_number = int(page)
        except ValueError as exc:
            raise ValidationError({'page': 'Must be a positive integer.'}) from exc
        if page_number < 1:
            raise ValidationError({'page': 'Must be a positive integer.'})
        params['page'] = page_number

        page_size = request.query_params.get('page_size')
        if page_size is not None:
            try:
                page_size_number = int(page_size)
            except ValueError as exc:
                raise ValidationError(
                    {'page_size': 'Must be an integer between 1 and 40.'}
                ) from exc
            if not 1 <= page_size_number <= 40:
                raise ValidationError(
                    {'page_size': 'Must be an integer between 1 and 40.'}
                )
            params['page_size'] = page_size_number

        cache_key_params = json.dumps(params, sort_keys=True, ensure_ascii=False)
        cache_key_hash = hashlib.sha256(
            cache_key_params.encode('utf-8')
        ).hexdigest()
        cache_key = f'games:search:{cache_key_hash}'
        cached_result = cache.get(cache_key)
        if cached_result is not None:
            return Response(json.loads(cached_result))

        result = fetch_rawg('games', **params)
        cache.set(
            cache_key,
            json.dumps(result, ensure_ascii=False),
            timeout=GAME_SEARCH_CACHE_TIMEOUT,
        )
        return Response(result)


class GameDetailView(APIView):
    @swagger_auto_schema(
        responses={
            200: openapi.Response(
                'Game details returned by RAWG.',
                examples={
                    'application/json': {
                        'id': 12345,
                        'name': 'Example Game',
                        'description': 'Game description from RAWG.',
                        'background_image': 'https://example.com/game.jpg',
                        'released': '2025-01-15',
                        'metacritic': 82,
                        'genres': [{'name': 'Adventure'}],
                        'platforms': [{'platform': {'name': 'PC'}}],
                    }
                },
            )
        }
    )
    def get(self, request, external_id):
        data = fetch_rawg(f'games/{external_id}')
        save_rawg_game(data)
        return Response(data)


class GameSlugDetailView(APIView):
    @swagger_auto_schema(
        responses={
            200: openapi.Response(
                'Game details returned by RAWG.',
                examples={
                    'application/json': {
                        'id': 12345,
                        'slug': 'example-game',
                        'name': 'Example Game',
                        'description': 'Game description from RAWG.',
                    }
                },
            )
        }
    )
    def get(self, request, game_slug):
        data = fetch_rawg(f'games/{game_slug}')
        save_rawg_game({**data, 'slug': data.get('slug') or game_slug})
        return Response(data)
