from django.conf import settings
from django.db import models


class Notification(models.Model):
    class Type(models.TextChoices):
        FOLLOW = 'follow', 'Follow'
        LIKE = 'like', 'Like'
        COMMENT = 'comment', 'Comment'

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='notifications_sent',
    )
    notification_type = models.CharField(max_length=10, choices=Type.choices)
    game_log = models.ForeignKey(
        'logs.GameLog',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
    )
    comment = models.ForeignKey(
        'logs.Comment',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(
                fields=['recipient', 'is_read', '-created_at'],
                name='notif_rcpt_read_idx',
            ),
        ]

    def __str__(self):
        return f'{self.notification_type} notification for {self.recipient}'
