from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from notifications.api.serializers import (
    MarkNotificationsReadSerializer,
    NotificationSerializer,
)
from notifications.models import Notification


class NotificationPagination(PageNumberPagination):
    page_size = 20

    def get_paginated_response(self, data):
        unread_count = Notification.objects.filter(
            recipient=self.request.user,
            is_read=False,
        ).count()
        return Response({
            'count': self.page.paginator.count,
            'unread_count': unread_count,
            'next': self.get_next_link(),
            'previous': self.get_previous_link(),
            'results': data,
        })


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]
    pagination_class = NotificationPagination

    @swagger_auto_schema(
        manual_parameters=[
            openapi.Parameter(
                'page',
                openapi.IN_QUERY,
                description='Page number.',
                type=openapi.TYPE_INTEGER,
            ),
        ],
        responses={200: NotificationSerializer(many=True)},
        operation_description=(
            'List the authenticated user\'s notifications. Notifications remain '
            'stored until deleted along with their recipient.'
        ),
    )
    def get(self, request):
        notifications = Notification.objects.filter(
            recipient=request.user,
        )
        paginator = self.pagination_class()
        items = paginator.paginate_queryset(notifications, request, view=self)
        return paginator.get_paginated_response(
            NotificationSerializer(items, many=True).data
        )

    @swagger_auto_schema(
        request_body=MarkNotificationsReadSerializer,
        responses={
            200: openapi.Response(
                'Notifications marked as read.',
                examples={
                    'application/json': {
                        'updated_count': 2,
                        'unread_count': 0,
                    }
                },
            )
        },
        operation_description=(
            'Mark selected notifications as read with {"ids": [1, 2]}, or mark '
            'all as read with {"mark_all_read": true}.'
        ),
    )
    def patch(self, request):
        serializer = MarkNotificationsReadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        notifications = Notification.objects.filter(recipient=request.user)

        if serializer.validated_data.get('mark_all_read'):
            unread_notifications = notifications.filter(is_read=False)
        else:
            unread_notifications = notifications.filter(
                pk__in=serializer.validated_data['ids'],
                is_read=False,
            )

        updated_count = unread_notifications.update(is_read=True)
        unread_count = notifications.filter(is_read=False).count()
        return Response({
            'updated_count': updated_count,
            'unread_count': unread_count,
        })
