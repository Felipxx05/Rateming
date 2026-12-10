from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from games.models import Game


class GameAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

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
