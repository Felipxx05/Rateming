from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from games.models import Game
from logs.models import GameLog
from users.models import User


class UserApiTests(APITestCase):
    def setUp(self):
        self.viewer = User.objects.create_user(username='viewer', password='password')
        self.profile = User.objects.create_user(
            username='profile',
            password='password',
            bio='User profile',
            email='profile@example.com',
        )
        self.game = Game.objects.create(
            external_id=3498,
            slug='grand-theft-auto-v',
            title='Grand Theft Auto V',
        )
        self.client.force_authenticate(user=self.viewer)

    def test_retrieves_the_requested_user(self):
        self.client.force_authenticate(user=None)
        response = self.client.get(
            reverse('user-detail', kwargs={'username': self.profile.username})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['username'], 'profile')
        self.assertEqual(response.data['bio'], 'User profile')
        self.assertEqual(response.data['followers_count'], 0)
        self.assertEqual(response.data['following_count'], 0)
        self.assertNotIn('email', response.data)

    def test_returns_not_found_for_unknown_user(self):
        response = self.client.get(
            reverse('user-detail', kwargs={'username': 'missing-user'})
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_registration_does_not_return_the_password(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'new-user',
                'email': 'new@example.com',
                'password': 'safe-test-password',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn('password', response.data)

    def test_patch_updates_only_the_authenticated_user(self):
        response = self.client.patch(
            '/api/auth/user/',
            {'bio': 'Updated bio'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.viewer.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(self.viewer.bio, 'Updated bio')
        self.assertEqual(self.profile.bio, 'User profile')

    def test_delete_removes_only_the_authenticated_user(self):
        response = self.client.delete('/api/auth/user/')

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(User.objects.filter(pk=self.viewer.pk).exists())
        self.assertTrue(User.objects.filter(pk=self.profile.pk).exists())

    def test_user_can_follow_another_user(self):
        response = self.client.post(
            reverse('user-follow', kwargs={'username': self.profile.username})
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertTrue(self.viewer.following.filter(pk=self.profile.pk).exists())

        response = self.client.get(
            reverse('user-detail', kwargs={'username': self.profile.username})
        )
        self.assertEqual(response.data['followers_count'], 1)

    def test_anyone_can_view_a_users_following_list(self):
        another_profile = User.objects.create_user(
            username='another-profile',
            password='password',
            email='private@example.com',
        )
        self.viewer.following.add(self.profile, another_profile)
        self.client.force_authenticate(user=None)

        response = self.client.get(
            reverse('user-following', kwargs={'username': self.viewer.username})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [user['username'] for user in response.data],
            ['another-profile', 'profile'],
        )
        self.assertIsNone(response.data[0]['bio'])
        self.assertNotIn('email', response.data[0])

    def test_anyone_can_view_a_users_followers_list(self):
        self.profile.followers.add(self.viewer)
        self.client.force_authenticate(user=None)

        response = self.client.get(
            reverse('user-followers', kwargs={'username': self.profile.username})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [user['username'] for user in response.data],
            [self.viewer.username],
        )

    def test_user_can_add_and_remove_a_favorite_game(self):
        response = self.client.post(
            reverse('favorite-list'),
            {'game': self.game.slug},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['slug'], self.game.slug)
        self.assertTrue(self.viewer.favorite_games.filter(pk=self.game.pk).exists())

        duplicate_response = self.client.post(
            reverse('favorite-list'),
            {'game': self.game.external_id},
            format='json',
        )
        self.assertEqual(duplicate_response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.viewer.favorite_games.count(), 1)

        delete_response = self.client.delete(
            reverse(
                'favorite-detail',
                kwargs={'game_identifier': self.game.slug},
            )
        )
        self.assertEqual(delete_response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(self.viewer.favorite_games.filter(pk=self.game.pk).exists())

        self.viewer.favorite_games.add(self.game)
        delete_by_id_response = self.client.delete(
            reverse(
                'favorite-detail',
                kwargs={'game_identifier': self.game.external_id},
            )
        )
        self.assertEqual(
            delete_by_id_response.status_code,
            status.HTTP_204_NO_CONTENT,
        )
        self.assertFalse(self.viewer.favorite_games.filter(pk=self.game.pk).exists())

    def test_users_can_view_another_users_favorite_games(self):
        self.profile.favorite_games.add(self.game)
        GameLog.objects.create(
            user=self.profile,
            game=self.game,
            rating='4.5',
            review='My review should not be needed to show the rating.',
        )
        self.client.force_authenticate(user=None)

        response = self.client.get(
            reverse('user-favorites', kwargs={'username': self.profile.username})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['external_id'], self.game.external_id)
        self.assertEqual(response.data[0]['slug'], self.game.slug)
        self.assertEqual(response.data[0]['rating'], '4.5')

    def test_favorite_without_game_log_has_null_rating(self):
        self.profile.favorite_games.add(self.game)
        self.client.force_authenticate(user=None)

        response = self.client.get(
            reverse('user-favorites', kwargs={'username': self.profile.username})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data[0]['rating'])

    def test_favorite_creation_and_removal_require_authentication(self):
        self.client.force_authenticate(user=None)

        create_response = self.client.post(
            reverse('favorite-list'),
            {'game': self.game.slug},
            format='json',
        )
        delete_response = self.client.delete(
            reverse(
                'favorite-detail',
                kwargs={'game_identifier': self.game.external_id},
            )
        )

        self.assertEqual(create_response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(delete_response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_favorite_creation_rejects_unknown_game_slug_or_id(self):
        response = self.client.post(
            reverse('favorite-list'),
            {'game': 'missing-game'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(self.profile.favorite_games.exists())

    def test_profile_favorites_route_is_read_only(self):
        response = self.client.post(
            reverse('user-favorites', kwargs={'username': self.viewer.username}),
            {'game': self.game.slug},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertFalse(self.viewer.favorite_games.exists())

    def test_user_can_add_and_remove_games_from_backlog_by_slug_or_id(self):
        response = self.client.post(
            reverse('backlog-list'),
            {'game': self.game.slug},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(self.viewer.backlog_games.filter(pk=self.game.pk).exists())

        duplicate_response = self.client.post(
            reverse('backlog-list'),
            {'game': self.game.external_id},
            format='json',
        )
        self.assertEqual(duplicate_response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.viewer.backlog_games.count(), 1)

        self.client.force_authenticate(user=None)
        list_response = self.client.get(
            reverse('user-backlog', kwargs={'username': self.viewer.username})
        )
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.data[0]['slug'], self.game.slug)

        self.client.force_authenticate(user=self.viewer)
        delete_response = self.client.delete(
            reverse(
                'backlog-detail',
                kwargs={'game_identifier': self.game.external_id},
            )
        )
        self.assertEqual(delete_response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(self.viewer.backlog_games.filter(pk=self.game.pk).exists())

    def test_backlog_changes_require_authentication(self):
        self.client.force_authenticate(user=None)

        create_response = self.client.post(
            reverse('backlog-list'),
            {'game': self.game.slug},
            format='json',
        )
        delete_response = self.client.delete(
            reverse(
                'backlog-detail',
                kwargs={'game_identifier': self.game.slug},
            )
        )

        self.assertEqual(create_response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(delete_response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_following_is_one_way_and_duplicate_follow_is_idempotent(self):
        url = reverse('user-follow', kwargs={'username': self.profile.username})

        self.client.post(url)
        self.client.post(url)

        self.assertTrue(self.viewer.following.filter(pk=self.profile.pk).exists())
        self.assertFalse(self.profile.following.filter(pk=self.viewer.pk).exists())
        self.assertEqual(self.profile.followers.count(), 1)

    def test_user_can_unfollow_another_user(self):
        self.viewer.following.add(self.profile)

        response = self.client.delete(
            reverse('user-follow', kwargs={'username': self.profile.username})
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(self.viewer.following.filter(pk=self.profile.pk).exists())

    def test_user_cannot_follow_themselves(self):
        response = self.client.post(
            reverse('user-follow', kwargs={'username': self.viewer.username})
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
