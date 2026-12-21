from django.urls import path

from games.api.views import GameDetailView, GameSearchView, GameSlugDetailView

urlpatterns = [
    path('', GameSearchView.as_view(), name='game-search'),
    path(
        'slug/<slug:slug>/',
        GameSlugDetailView.as_view(),
        name='game-detail-by-slug',
    ),
    path('<int:external_id>/', GameDetailView.as_view(), name='game-detail'),
]
