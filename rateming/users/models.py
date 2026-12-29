from django.db import models
from django.contrib.auth.models import AbstractUser

# Register your models here.
class User(AbstractUser):
    bio = models.TextField(max_length=500, blank=True, null=True)
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    following = models.ManyToManyField(
        'self',
        symmetrical=False,
        related_name='followers',
        blank=True,
    )
    favorite_games = models.ManyToManyField(
        'games.Game',
        related_name='favorited_by',
        blank=True,
    )
    backlog_games = models.ManyToManyField(
        'games.Game',
        related_name='backlogged_by',
        blank=True,
    )