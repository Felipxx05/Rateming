from django.urls import path

from games.api.views import GameDetailView, GameSearchView

urlpatterns = [
    path('', GameSearchView.as_view(), name='game-search'),
    path('<int:external_id>/', GameDetailView.as_view(), name='game-detail'),
]
