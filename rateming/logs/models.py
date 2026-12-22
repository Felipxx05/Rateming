from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, StepValueValidator
from django.db import models
from users.models import User
from games.models import Game


class GameLog(models.Model):
    class Status(models.TextChoices):
        PLAYING = 'playing', 'Jugando'
        COMPLETED = 'completed', 'Completado'
        PENDING = 'pending', 'Pendiente'
        ABANDONED = 'abandoned', 'Abandonado'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='game_logs',)
    
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name='logs')

    likes = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='liked_game_logs',
        blank=True,
    )
    
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    
    rating = models.DecimalField(
        max_digits=2,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(Decimal('0.5')),
            MaxValueValidator(Decimal('5.0')),
            StepValueValidator(Decimal('0.5'), offset=Decimal('0.5')),
        ],
    )
    review = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'game'],
                name='unique_user_game_log',
            ),
        ]
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user} - {self.game} ({self.get_status_display()})'


class Comment(models.Model):
    game_log = models.ForeignKey(
        GameLog,
        on_delete=models.CASCADE,
        related_name='comments',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='game_log_comments',
    )
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f'Comment by {self.user} on review {self.game_log_id}'
    