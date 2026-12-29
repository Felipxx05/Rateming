from django.urls import path

from logs.api.views import (
    FeedGameListView,
    FeedReviewListView,
    FollowingReviewListView,
    CommentDetailView,
    CommentListCreateView,
    GameGameLogListView,
    GameLogCreateView,
    GameLogDetailView,
    GameLogLikeView,
    UserGameLogDetailView,
    UserGameLogListView,
    UserGamesListView,
)

urlpatterns = [
    path('feed/reviews/', FeedReviewListView.as_view(), name='feed-reviews'),
    path(
        'feed/reviews/following/',
        FollowingReviewListView.as_view(),
        name='feed-following-reviews',
    ),
    path('feed/games/', FeedGameListView.as_view(), name='feed-games'),
    path('logs/', GameLogCreateView.as_view(), name='game-log-create'),
    path('logs/<int:log_id>/', GameLogDetailView.as_view(), name='game-log-detail'),
    path(
        'logs/<int:log_id>/likes/',
        GameLogLikeView.as_view(),
        name='game-log-likes',
    ),
    path(
        'logs/<int:log_id>/comments/',
        CommentListCreateView.as_view(),
        name='game-log-comments',
    ),
    path(
        'comments/<int:comment_id>/',
        CommentDetailView.as_view(),
        name='comment-detail',
    ),
    path(
        'user/<str:username>/logs/',
        UserGameLogListView.as_view(),
        name='user-game-logs',
    ),
    path(
        'user/<str:username>/games/',
        UserGamesListView.as_view(),
        name='user-games',
    ),
    path(
        'user/<str:username>/<slug:game_slug>/log/',
        UserGameLogDetailView.as_view(),
        name='user-game-log-detail',
    ),
    path(
        'games/<slug:game_slug>/logs/',
        GameGameLogListView.as_view(),
        name='game-logs',
    ),
]
