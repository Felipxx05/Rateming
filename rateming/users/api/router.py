from django.urls import path
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)
from users.api.views import (
    BacklogDetailView,
    BacklogListView,
    FavoriteDetailView,
    FavoriteListView,
    UserDetailView,
    UserFavoriteListView,
    UserFollowersListView,
    UserFollowView,
    UserRegister,
    UserFollowingListView,
    UserBacklogListView,
    UserView,
)

urlpatterns = [
    path('auth/register/', UserRegister.as_view()),
    path('auth/user/', UserView.as_view()),
    path('user/<str:username>/', UserDetailView.as_view(), name='user-detail'),
    path(
        'user/<str:username>/followers/',
        UserFollowersListView.as_view(),
        name='user-followers',
    ),
    path(
        'user/<str:username>/following/',
        UserFollowingListView.as_view(),
        name='user-following',
    ),
    path(
        'user/<str:username>/follow/',
        UserFollowView.as_view(),
        name='user-follow',
    ),
    path(
        'user/<str:username>/favorites/',
        UserFavoriteListView.as_view(),
        name='user-favorites',
    ),
    path(
        'user/<str:username>/backlog/',
        UserBacklogListView.as_view(),
        name='user-backlog',
    ),
    path('favorites/', FavoriteListView.as_view(), name='favorite-list'),
    path(
        'favorites/<str:game_identifier>/',
        FavoriteDetailView.as_view(),
        name='favorite-detail',
    ),
    path('backlog/', BacklogListView.as_view(), name='backlog-list'),
    path(
        'backlog/<str:game_identifier>/',
        BacklogDetailView.as_view(),
        name='backlog-detail',
    ),
    path('auth/login/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
]