from django.urls import path

from notifications.api.views import NotificationListView

urlpatterns = [
    path('', NotificationListView.as_view(), name='notification-list'),
]
