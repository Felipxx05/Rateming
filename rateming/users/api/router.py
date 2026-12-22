from django.urls import path
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)
from users.api.views import (
    FollowingUserListView,
    UserDetailView,
    UserFollowView,
    UserRegister,
    UserView,
)

urlpatterns = [
    path('auth/register/', UserRegister.as_view()),
    path('auth/user/', UserView.as_view()),
    path(
        'auth/user/following/',
        FollowingUserListView.as_view(),
        name='user-following',
    ),
    path('user/<str:username>/', UserDetailView.as_view(), name='user-detail'),
    path(
        'user/<str:username>/follow/',
        UserFollowView.as_view(),
        name='user-follow',
    ),
    path('auth/login/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
]