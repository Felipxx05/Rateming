from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from games.models import Game
from games.tasks import refresh_catalog_game_metadata, sync_recent_rawg_releases


@override_settings(
    CACHES={
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        }
    }
)
class GameAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        cache.clear()

    @patch('games.api.views.fetch_rawg')
    def test_search_forwards_search_and_pagination_to_rawg(self, fetch_rawg):
        payload = {'count': 1, 'results': [{'id': 42, 'name': 'Example'}]}
        fetch_rawg.return_value = payload

        response = self.client.get(
            '/api/games/?search=example&page=2&page_size=10'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), payload)
        fetch_rawg.assert_called_once_with(
            'games', search='example', page=2, page_size=10
        )

    @patch('games.api.views.fetch_rawg')
    def test_search_caches_json_response_for_24_hours(self, fetch_rawg):
        payload = {'count': 1, 'results': [{'id': 42, 'name': 'Example'}]}
        fetch_rawg.return_value = payload

        first_response = self.client.get('/api/games/?search=example')
        second_response = self.client.get('/api/games/?search=example')

        self.assertEqual(first_response.json(), payload)
        self.assertEqual(second_response.json(), payload)
        fetch_rawg.assert_called_once_with('games', page=1, search='example')

    @patch('games.api.views.cache.set')
    @patch('games.api.views.fetch_rawg')
    def test_search_cache_expires_after_24_hours(self, fetch_rawg, cache_set):
        payload = {'count': 0, 'results': []}
        fetch_rawg.return_value = payload

        self.client.get('/api/games/?search=example')

        cache_set.assert_called_once()
        self.assertEqual(
            cache_set.call_args.args[1],
            '{"count": 0, "results": []}',
        )
        self.assertEqual(cache_set.call_args.kwargs['timeout'], 86400)

    @patch('games.tasks.fetch_rawg')
    def test_release_sync_adds_new_rawg_games(self, fetch_rawg):
        fetch_rawg.return_value = {
            'count': 1,
            'results': [{'id': 42, 'name': 'New release'}],
        }

        result = sync_recent_rawg_releases.run()

        self.assertEqual(result['synced'], 1)
        self.assertTrue(Game.objects.filter(external_id=42).exists())
        self.assertEqual(fetch_rawg.call_args.args[0], 'games')

    @patch('games.tasks.fetch_rawg')
    def test_metadata_sync_updates_existing_metacritic_score(self, fetch_rawg):
        Game.objects.create(external_id=42, title='Example', metacritic=70)
        fetch_rawg.return_value = {
            'id': 42,
            'name': 'Example',
            'metacritic': 85,
        }

        result = refresh_catalog_game_metadata.run()

        self.assertEqual(result['refreshed'], 1)
        self.assertEqual(Game.objects.get(external_id=42).metacritic, 85)
        fetch_rawg.assert_called_once_with('games/42')

    @patch('games.api.views.fetch_rawg')
    def test_search_rejects_invalid_page_without_calling_rawg(self, fetch_rawg):
        response = self.client.get('/api/games/?page=0')

        self.assertEqual(response.status_code, 400)
        fetch_rawg.assert_not_called()

    @patch('games.api.views.fetch_rawg')
    def test_detail_caches_rawg_game_fields(self, fetch_rawg):
        fetch_rawg.return_value = {
            'id': 42,
            'name': 'Example',
            'released': '2024-01-02',
            'metacritic': 85,
            'genres': [{'name': 'Adventure'}],
            'platforms': [{'platform': {'name': 'PC'}}],
        }

        response = self.client.get('/api/games/42/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['id'], 42)
        game = Game.objects.get(external_id=42)
        self.assertEqual(game.title, 'Example')
        self.assertEqual(game.genres, ['Adventure'])
        self.assertEqual(game.platforms, ['PC'])

    @patch('games.api.views.fetch_rawg')
    def test_detail_updates_existing_cached_game(self, fetch_rawg):
        Game.objects.create(external_id=42, title='Old title')
        fetch_rawg.return_value = {'id': 42, 'name': 'Updated title'}

        response = self.client.get('/api/games/42/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Game.objects.count(), 1)
        self.assertEqual(Game.objects.get(external_id=42).title, 'Updated title')

    @patch('games.api.views.fetch_rawg')
    def test_detail_by_slug_fetches_and_caches_game(self, fetch_rawg):
        fetch_rawg.return_value = {
            'id': 42,
            'name': 'Example Game',
        }

        response = self.client.get('/api/games/slug/example-game/')

        self.assertEqual(response.status_code, 200)
        fetch_rawg.assert_called_once_with('games/example-game')
        self.assertEqual(
            Game.objects.get(external_id=42).slug,
            'example-game',
        )
