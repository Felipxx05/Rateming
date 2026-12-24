from rest_framework import serializers

from notifications.models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    actor = serializers.SlugRelatedField(
        read_only=True,
        slug_field='username',
    )
    game_log_id = serializers.IntegerField(read_only=True)
    comment_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Notification
        fields = [
            'id',
            'actor',
            'notification_type',
            'game_log_id',
            'comment_id',
            'is_read',
            'created_at',
        ]


class MarkNotificationsReadSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=False,
    )
    mark_all_read = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        has_ids = 'ids' in attrs
        mark_all_read = attrs.get('mark_all_read', False)
        if has_ids == mark_all_read:
            raise serializers.ValidationError(
                'Provide notification ids or set mark_all_read to true.'
            )
        return attrs
