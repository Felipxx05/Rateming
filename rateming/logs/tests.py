from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from games.models import Game
from logs.models import Comment, GameLog
from logs.tasks import refresh_feed_cache


class GameLogModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='gamer',
            password='test-password',
        )
        self.game = Game.objects.create(external_id=1, title='Example game')

    def test_user_cannot_create_duplicate_log_for_same_game(self):
        GameLog.objects.create(user=self.user, game=self.game)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                GameLog.objects.create(user=self.user, game=self.game)

    def test_rating_accepts_half_stars_and_rejects_other_steps(self):
        log = GameLog(user=self.user, game=self.game, rating=Decimal('3.5'))
        log.full_clean()

        log.rating = Decimal('3.7')
        with self.assertRaises(ValidationError):
            log.full_clean()


@override_settings(
    CACHES={
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        }
    }
)
class GameLogAPITests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = get_user_model().objects.create_user(
            username='gamer',
            password='test-password',
        )
        self.other_user = get_user_model().objects.create_user(
            username='another-gamer',
            password='test-password',
        )
        self.game = Game.objects.create(
            external_id=100,
            slug='example-game',
            title='Example game',
        )
        self.other_game = Game.objects.create(
            external_id=200,
            slug='another-game',
            title='Another game',
        )

    def test_only_authenticated_users_can_create_logs(self):
        response = self.client.post(
            '/api/logs/',
            {'game': self.game.external_id, 'review': 'Great game'},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(GameLog.objects.count(), 0)

    def test_create_updates_existing_log_for_same_user_and_game(self):
        self.client.force_authenticate(user=self.user)
        payload = {
            'game': self.game.external_id,
            'status': GameLog.Status.PLAYING,
            'rating': '4.0',
            'review': 'First thoughts',
        }

        first_response = self.client.post('/api/logs/', payload)
        payload['status'] = GameLog.Status.COMPLETED
        payload['review'] = 'Finished it'
        second_response = self.client.post('/api/logs/', payload)

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(GameLog.objects.count(), 1)
        log = GameLog.objects.get(user=self.user, game=self.game)
        self.assertEqual(log.status, GameLog.Status.COMPLETED)
        self.assertEqual(log.review, 'Finished it')

    def test_create_log_accepts_game_slug(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            '/api/logs/',
            {'game': self.game.slug, 'review': 'Great game'},
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['game']['slug'], self.game.slug)
        self.assertTrue(
            GameLog.objects.filter(user=self.user, game=self.game).exists()
        )

    def test_completing_a_game_removes_backlog_but_keeps_played_game_entry(self):
        self.user.backlog_games.add(self.game)
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            '/api/logs/',
            {
                'game': self.game.external_id,
                'status': GameLog.Status.COMPLETED,
                'review': 'Finished it',
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertFalse(self.user.backlog_games.filter(pk=self.game.pk).exists())
        self.assertTrue(
            GameLog.objects.filter(
                user=self.user,
                game=self.game,
                status=GameLog.Status.COMPLETED,
            ).exists()
        )

        backlog_response = self.client.post(
            '/api/backlog/',
            {'game': self.game.slug},
        )
        self.assertEqual(backlog_response.status_code, 201)
        self.assertTrue(self.user.backlog_games.filter(pk=self.game.pk).exists())

    def test_updating_game_to_completed_removes_it_from_backlog(self):
        game_log = GameLog.objects.create(
            user=self.user,
            game=self.game,
            status=GameLog.Status.PLAYING,
        )
        self.user.backlog_games.add(self.game)
        self.client.force_authenticate(user=self.user)

        response = self.client.patch(
            f'/api/logs/{game_log.id}/',
            {'status': GameLog.Status.COMPLETED},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.user.backlog_games.filter(pk=self.game.pk).exists())

    def test_user_games_list_excludes_pending_and_includes_other_statuses(self):
        statuses = [
            GameLog.Status.PLAYING,
            GameLog.Status.COMPLETED,
            GameLog.Status.ABANDONED,
            GameLog.Status.PENDING,
        ]
        games = [
            self.game,
            self.other_game,
            Game.objects.create(
                external_id=301,
                slug='third-game',
                title='Third game',
            ),
            Game.objects.create(
                external_id=302,
                slug='fourth-game',
                title='Fourth game',
            ),
        ]
        for game, game_status in zip(games, statuses):
            GameLog.objects.create(
                user=self.user,
                game=game,
                status=game_status,
                rating=Decimal('4.5'),
                review='Review should not be exposed in this list',
            )
        self.game.background_image = 'https://example.com/example-game.jpg'
        self.game.save(update_fields=['background_image'])

        response = self.client.get(f'/api/user/{self.user.username}/games/')

        self.assertEqual(response.status_code, 200)
        results_by_status = {
            item['status']: item for item in response.json()
        }
        self.assertEqual(
            set(results_by_status),
            set(statuses[:3]),
        )
        for item in response.json():
            self.assertEqual(
                set(item),
                {'title', 'background_image', 'status', 'rating'},
            )
            self.assertEqual(item['rating'], '4.5')

        playing_game = results_by_status[GameLog.Status.PLAYING]
        self.assertEqual(playing_game['title'], self.game.title)
        self.assertEqual(
            playing_game['background_image'],
            'https://example.com/example-game.jpg',
        )

    def test_user_logs_can_be_filtered_by_status(self):
        completed_log = GameLog.objects.create(
            user=self.user,
            game=self.game,
            status=GameLog.Status.COMPLETED,
        )
        GameLog.objects.create(
            user=self.user,
            game=self.other_game,
            status=GameLog.Status.PLAYING,
        )

        response = self.client.get(
            f'/api/user/{self.user.username}/logs/?status=completed'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.json()], [completed_log.id])

    def test_game_logs_list_only_reviews_for_requested_game(self):
        matching_log = GameLog.objects.create(
            user=self.user,
            game=self.game,
        )
        GameLog.objects.create(user=self.other_user, game=self.other_game)

        response = self.client.get(f'/api/games/{self.game.slug}/logs/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.json()], [matching_log.id])
        self.assertEqual(response.json()[0]['game']['slug'], self.game.slug)
        old_id_route_response = self.client.get(
            f'/api/games/{self.game.external_id}/logs/'
        )
        self.assertEqual(old_id_route_response.status_code, 404)

    def test_user_game_log_detail_returns_review_by_username_and_game_slug(self):
        log = GameLog.objects.create(
            user=self.user,
            game=self.game,
            review='A great game',
        )
        Comment.objects.create(
            game_log=log,
            user=self.other_user,
            content='First comment',
        )
        Comment.objects.create(
            game_log=log,
            user=self.user,
            content='Second comment',
        )

        response = self.client.get(
            f'/api/user/{self.user.username}/{self.game.slug}/log/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['id'], log.id)
        self.assertEqual(response.json()['user'], self.user.username)
        self.assertEqual(response.json()['game']['slug'], self.game.slug)
        self.assertEqual(response.json()['review'], 'A great game')
        self.assertEqual(response.json()['comments_count'], 2)

    def test_user_game_log_detail_returns_404_for_missing_review(self):
        response = self.client.get(
            f'/api/user/{self.user.username}/{self.game.slug}/log/'
        )

        self.assertEqual(response.status_code, 404)

    def test_authenticated_user_can_like_a_review_and_remove_the_like(self):
        log = GameLog.objects.create(user=self.user, game=self.game)
        self.client.force_authenticate(user=self.other_user)
        likes_url = f'/api/logs/{log.id}/likes/'

        first_like = self.client.post(likes_url)
        repeated_like = self.client.post(likes_url)

        self.assertEqual(first_like.status_code, 200)
        self.assertEqual(first_like.json(), {'likes_count': 1})
        self.assertEqual(repeated_like.json(), {'likes_count': 1})
        self.assertTrue(log.likes.filter(pk=self.other_user.pk).exists())

        public_list = self.client.get(f'/api/games/{self.game.slug}/logs/')
        self.assertEqual(public_list.status_code, 200)
        self.assertEqual(public_list.json()[0]['user'], self.user.username)
        self.assertEqual(public_list.json()[0]['likes_count'], 1)

        remove_like = self.client.delete(likes_url)
        self.assertEqual(remove_like.status_code, 200)
        self.assertEqual(remove_like.json(), {'likes_count': 0})

    def test_anonymous_user_cannot_like_a_review(self):
        log = GameLog.objects.create(user=self.user, game=self.game)

        response = self.client.post(f'/api/logs/{log.id}/likes/')

        self.assertEqual(response.status_code, 401)
        self.assertEqual(log.likes.count(), 0)

    def test_comments_are_public_and_authenticated_users_can_create_them(self):
        log = GameLog.objects.create(user=self.user, game=self.game)
        comments_url = f'/api/logs/{log.id}/comments/'

        empty_response = self.client.get(comments_url)
        self.assertEqual(empty_response.status_code, 200)
        self.assertEqual(empty_response.json(), [])

        anonymous_response = self.client.post(
            comments_url,
            {'content': 'A thoughtful comment'},
        )
        self.assertEqual(anonymous_response.status_code, 401)

        self.client.force_authenticate(user=self.other_user)
        create_response = self.client.post(
            comments_url,
            {'content': 'A thoughtful comment'},
        )

        self.assertEqual(create_response.status_code, 201)
        self.assertEqual(create_response.json()['user'], self.other_user.username)
        self.assertEqual(create_response.json()['content'], 'A thoughtful comment')
        self.assertEqual(Comment.objects.get().game_log, log)

    def test_comment_author_can_update_and_delete_comment(self):
        log = GameLog.objects.create(user=self.user, game=self.game)
        comment = Comment.objects.create(
            game_log=log,
            user=self.user,
            content='Original comment',
        )
        comment_url = f'/api/comments/{comment.id}/'
        self.client.force_authenticate(user=self.user)

        update_response = self.client.patch(
            comment_url,
            {'content': 'Edited comment'},
        )

        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(update_response.json()['content'], 'Edited comment')

        delete_response = self.client.delete(comment_url)

        self.assertEqual(delete_response.status_code, 204)
        self.assertFalse(Comment.objects.filter(pk=comment.id).exists())

    def test_users_cannot_update_or_delete_another_users_comment(self):
        log = GameLog.objects.create(user=self.user, game=self.game)
        comment = Comment.objects.create(
            game_log=log,
            user=self.user,
            content='Original comment',
        )
        self.client.force_authenticate(user=self.other_user)

        update_response = self.client.patch(
            f'/api/comments/{comment.id}/',
            {'content': 'Changed by someone else'},
        )
        delete_response = self.client.delete(f'/api/comments/{comment.id}/')

        self.assertEqual(update_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)
        comment.refresh_from_db()
        self.assertEqual(comment.content, 'Original comment')
        self.assertTrue(Comment.objects.filter(pk=comment.id).exists())

    def test_comment_detail_is_public_but_updates_require_authentication(self):
        log = GameLog.objects.create(user=self.user, game=self.game)
        comment = Comment.objects.create(
            game_log=log,
            user=self.user,
            content='Public comment',
        )

        get_response = self.client.get(f'/api/comments/{comment.id}/')
        update_response = self.client.patch(
            f'/api/comments/{comment.id}/',
            {'content': 'Edited'},
        )

        self.assertEqual(get_response.status_code, 200)
        self.assertEqual(get_response.json()['content'], 'Public comment')
        self.assertEqual(update_response.status_code, 401)

    def test_feed_reviews_defaults_to_popular_from_the_last_week(self):
        popular_log = GameLog.objects.create(user=self.user, game=self.game)
        newest_log = GameLog.objects.create(
            user=self.other_user,
            game=self.other_game,
        )
        outsider = get_user_model().objects.create_user(
            username='outsider',
            password='test-password',
        )
        stale_log = GameLog.objects.create(
            user=outsider,
            game=Game.objects.create(
                external_id=300,
                slug='third-game',
                title='Third game',
            ),
        )
        popular_log.likes.add(self.other_user)
        stale_log.likes.add(self.user, self.other_user)
        GameLog.objects.filter(pk=popular_log.pk).update(
            created_at=timezone.now() - timedelta(days=1)
        )
        GameLog.objects.filter(pk=stale_log.pk).update(
            created_at=timezone.now() - timedelta(days=8)
        )

        response = self.client.get('/api/feed/reviews/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item['id'] for item in response.json()['results']],
            [popular_log.id, newest_log.id],
        )

    def test_feed_reviews_can_be_sorted_by_popularity(self):
        less_popular = GameLog.objects.create(
            user=self.user,
            game=self.game,
        )
        popular = GameLog.objects.create(
            user=self.other_user,
            game=self.other_game,
        )
        popular.likes.add(self.user)

        response = self.client.get('/api/feed/reviews/?sort=popular')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['results'][0]['id'], popular.id)
        self.assertEqual(response.json()['results'][0]['likes_count'], 1)
        self.assertNotEqual(response.json()['results'][0]['id'], less_popular.id)

    def test_following_feed_requires_authentication(self):
        response = self.client.get('/api/feed/reviews/following/')

        self.assertEqual(response.status_code, 401)

    def test_following_feed_returns_latest_reviews_only_from_followed_users(self):
        self.user.following.add(self.other_user)
        older_log = GameLog.objects.create(
            user=self.other_user,
            game=self.game,
            review='Older review',
        )
        newer_log = GameLog.objects.create(
            user=self.other_user,
            game=self.other_game,
            review='Newer review',
        )
        outsider = get_user_model().objects.create_user(
            username='outsider',
            password='test-password',
        )
        GameLog.objects.create(
            user=outsider,
            game=Game.objects.create(
                external_id=300,
                slug='third-game',
                title='Third game',
            ),
            review='Not followed',
        )
        GameLog.objects.filter(pk=older_log.pk).update(
            created_at=timezone.now() - timedelta(days=1)
        )
        self.client.force_authenticate(user=self.user)

        response = self.client.get('/api/feed/reviews/following/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item['id'] for item in response.json()['results']],
            [newer_log.id, older_log.id],
        )

    def test_following_feed_shows_new_reviews_on_the_next_request(self):
        self.user.following.add(self.other_user)
        self.client.force_authenticate(user=self.user)
        empty_response = self.client.get('/api/feed/reviews/following/')
        self.assertEqual(empty_response.json()['results'], [])

        log = GameLog.objects.create(user=self.other_user, game=self.game)
        response = self.client.get('/api/feed/reviews/following/')

        self.assertEqual(
            [item['id'] for item in response.json()['results']],
            [log.id],
        )

    def test_feed_games_ranks_recently_discussed_games(self):
        GameLog.objects.create(user=self.user, game=self.game)
        GameLog.objects.create(user=self.other_user, game=self.game)
        GameLog.objects.create(user=self.user, game=self.other_game)

        response = self.client.get('/api/feed/games/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['results'][0]['external_id'], self.game.external_id)
        self.assertEqual(response.json()['results'][0]['review_count'], 2)

    def test_feed_games_excludes_activity_older_than_seven_days(self):
        old_log = GameLog.objects.create(user=self.user, game=self.game)
        GameLog.objects.filter(pk=old_log.pk).update(
            created_at=timezone.now() - timedelta(days=8)
        )

        response = self.client.get('/api/feed/games/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['results'], [])

    def test_midnight_feed_task_invalidates_cached_trends(self):
        first_response = self.client.get('/api/feed/games/')
        self.assertEqual(first_response.json()['results'], [])

        GameLog.objects.create(user=self.user, game=self.game)
        cached_response = self.client.get('/api/feed/games/')
        self.assertEqual(cached_response.json()['results'], [])

        refresh_feed_cache.run()
        refreshed_response = self.client.get('/api/feed/games/')
        self.assertEqual(
            refreshed_response.json()['results'][0]['external_id'],
            self.game.external_id,
        )

    def test_feed_reviews_rejects_unknown_sort_order(self):
        response = self.client.get('/api/feed/reviews/?sort=oldest')

        self.assertEqual(response.status_code, 400)

    def test_only_owner_can_update_or_delete_log(self):
        log = GameLog.objects.create(user=self.user, game=self.game)
        self.client.force_authenticate(user=self.other_user)

        update_response = self.client.patch(
            f'/api/logs/{log.id}/',
            {'review': 'Not mine'},
        )
        delete_response = self.client.delete(f'/api/logs/{log.id}/')

        self.assertEqual(update_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)
        self.assertTrue(GameLog.objects.filter(pk=log.id).exists())
        self.assertEqual(log.review, '')

        self.client.force_authenticate(user=self.user)
        update_response = self.client.patch(
            f'/api/logs/{log.id}/',
            {'review': 'My review'},
        )
        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(
            GameLog.objects.get(pk=log.id).review,
            'My review',
        )

        delete_response = self.client.delete(f'/api/logs/{log.id}/')
        self.assertEqual(delete_response.status_code, 204)
        self.assertFalse(GameLog.objects.filter(pk=log.id).exists())
