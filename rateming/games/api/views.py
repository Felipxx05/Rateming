from django.utils.dateparse import parse_date
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from games.models import Game
from games.services.rawg import RawgAPIError, fetch_rawg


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

        return Response(fetch_rawg('games', **params))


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

        game_id = data.get('id')
        title = data.get('name')
        if not isinstance(game_id, int) or not isinstance(title, str):
            raise RawgAPIError(detail='RAWG returned incomplete game details.')

        released = parse_date(data.get('released') or '')
        metacritic = data.get('metacritic')
        if not isinstance(metacritic, int) or not 0 <= metacritic <= 32767:
            metacritic = None
        genres = data.get('genres')
        platforms = data.get('platforms')
        if not isinstance(genres, list):
            genres = []
        if not isinstance(platforms, list):
            platforms = []

        Game.objects.update_or_create(
            external_id=game_id,
            defaults={
                'title': title,
                'background_image': data.get('background_image') or '',
                'released': released,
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
            },
        )
        return Response(data)
