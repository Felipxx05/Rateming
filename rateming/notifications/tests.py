from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from games.models import Game
from logs.models import Comment, GameLog
from notifications.models import Notification


class NotificationAPITests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.recipient = user_model.objects.create_user(
            username='recipient',
            password='test-password',
        )
        self.actor = user_model.objects.create_user(
            username='actor',
            password='test-password',
        )
        self.outsider = user_model.objects.create_user(
            username='outsider',
            password='test-password',
        )
        self.game = Game.objects.create(
            external_id=3498,
            slug='example-game',
            title='Example Game',
        )
        self.game_log = GameLog.objects.create(
            user=self.recipient,
            game=self.game,
        )
        self.client = APIClient()

    def test_notifications_are_created_for_follow_like_and_comment(self):
        follow_response = self.client.post('/api/user/recipient/follow/')
        self.assertEqual(follow_response.status_code, 401)

        self.client.force_authenticate(user=self.actor)
        follow_response = self.client.post('/api/user/recipient/follow/')
        self.assertEqual(follow_response.status_code, 204)

        like_response = self.client.post(
            f'/api/logs/{self.game_log.id}/likes/'
        )
        repeated_like_response = self.client.post(
            f'/api/logs/{self.game_log.id}/likes/'
        )
        self.assertEqual(like_response.status_code, 200)
        self.assertEqual(repeated_like_response.status_code, 200)

        comment_response = self.client.post(
            f'/api/logs/{self.game_log.id}/comments/',
            {'content': 'Great review'},
        )
        self.assertEqual(comment_response.status_code, 201)

        notifications = Notification.objects.filter(
            recipient=self.recipient,
        ).order_by('notification_type')
        self.assertEqual(notifications.count(), 3)
        self.assertEqual(
            set(notifications.values_list('notification_type', flat=True)),
            {
                Notification.Type.FOLLOW,
                Notification.Type.LIKE,
                Notification.Type.COMMENT,
            },
        )
        self.assertEqual(
            notifications.get(
                notification_type=Notification.Type.COMMENT
            ).comment_id,
            comment_response.data['id'],
        )

    def test_notification_list_is_private_and_get_does_not_mark_read(self):
        notification = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            notification_type=Notification.Type.FOLLOW,
        )
        Notification.objects.create(
            recipient=self.outsider,
            actor=self.actor,
            notification_type=Notification.Type.FOLLOW,
        )

        anonymous_response = self.client.get('/api/notifications/')
        self.assertEqual(anonymous_response.status_code, 401)

        self.client.force_authenticate(user=self.recipient)
        response = self.client.get('/api/notifications/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['unread_count'], 1)
        self.assertEqual(response.data['results'][0]['id'], notification.id)
        self.assertEqual(response.data['results'][0]['actor'], self.actor.username)
        notification.refresh_from_db()
        self.assertFalse(notification.is_read)

    def test_user_can_mark_selected_or_all_own_notifications_read(self):
        notification = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            notification_type=Notification.Type.FOLLOW,
        )
        other_notification = Notification.objects.create(
            recipient=self.outsider,
            actor=self.actor,
            notification_type=Notification.Type.FOLLOW,
        )
        self.client.force_authenticate(user=self.recipient)

        response = self.client.patch(
            '/api/notifications/',
            {'ids': [notification.id, other_notification.id]},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {'updated_count': 1, 'unread_count': 0})
        notification.refresh_from_db()
        other_notification.refresh_from_db()
        self.assertTrue(notification.is_read)
        self.assertFalse(other_notification.is_read)

        another_notification = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            notification_type=Notification.Type.LIKE,
            game_log=self.game_log,
        )
        response = self.client.patch(
            '/api/notifications/',
            {'mark_all_read': True},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {'updated_count': 1, 'unread_count': 0})
        another_notification.refresh_from_db()
        self.assertTrue(another_notification.is_read)

    def test_users_do_not_receive_notifications_for_their_own_actions(self):
        self.client.force_authenticate(user=self.recipient)

        follow_response = self.client.post('/api/user/recipient/follow/')
        like_response = self.client.post(
            f'/api/logs/{self.game_log.id}/likes/'
        )
        comment_response = self.client.post(
            f'/api/logs/{self.game_log.id}/comments/',
            {'content': 'My own comment'},
        )

        self.assertEqual(follow_response.status_code, 400)
        self.assertEqual(like_response.status_code, 200)
        self.assertEqual(comment_response.status_code, 201)
        self.assertFalse(
            Notification.objects.filter(recipient=self.recipient).exists()
        )
