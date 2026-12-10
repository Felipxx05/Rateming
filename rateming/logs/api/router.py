from django.urls import path

from logs.api.views import (
    FeedGameListView,
    FeedReviewListView,
    GameGameLogListView,
    GameLogCreateView,
    GameLogDetailView,
    GameLogLikeView,
    UserGameLogListView,
)

urlpatterns = [
    path('feed/reviews/', FeedReviewListView.as_view(), name='feed-reviews'),
    path('feed/games/', FeedGameListView.as_view(), name='feed-games'),
    path('logs/', GameLogCreateView.as_view(), name='game-log-create'),
    path('logs/<int:log_id>/', GameLogDetailView.as_view(), name='game-log-detail'),
    path(
        'logs/<int:log_id>/likes/',
        GameLogLikeView.as_view(),
        name='game-log-likes',
    ),
    path(
        'user/<str:username>/logs/',
        UserGameLogListView.as_view(),
        name='user-game-logs',
    ),
    path(
        'games/<int:external_id>/logs/',
        GameGameLogListView.as_view(),
        name='game-logs',
    ),
]
