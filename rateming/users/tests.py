from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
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

    def test_lists_users_followed_by_authenticated_user(self):
        another_profile = User.objects.create_user(
            username='another-profile',
            password='password',
            email='private@example.com',
        )
        self.viewer.following.add(self.profile, another_profile)

        response = self.client.get(reverse('user-following'))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [user['username'] for user in response.data],
            ['another-profile', 'profile'],
        )
        self.assertIsNone(response.data[0]['bio'])
        self.assertNotIn('email', response.data[0])

    def test_following_list_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(reverse('user-following'))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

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
