from rest_framework import serializers

from games.models import Game
from logs.models import Comment, GameLog


class GameSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Game
        fields = ['external_id', 'slug', 'title', 'background_image']


class GameLogReadSerializer(serializers.ModelSerializer):
    game = GameSummarySerializer(read_only=True)
    user = serializers.SlugRelatedField(read_only=True, slug_field='username')
    likes_count = serializers.SerializerMethodField()
    comments_count = serializers.SerializerMethodField()

    class Meta:
        model = GameLog
        fields = [
            'id',
            'user',
            'game',
            'status',
            'rating',
            'review',
            'likes_count',
            'comments_count',
            'created_at',
            'updated_at',
        ]

    def get_likes_count(self, obj):
        if hasattr(obj, 'likes_count'):
            return obj.likes_count
        return obj.likes.count()

    def get_comments_count(self, obj):
        if hasattr(obj, 'comments_count'):
            return obj.comments_count
        return obj.comments.count()


class UserGameSerializer(serializers.ModelSerializer):
    title = serializers.CharField(source='game.title', read_only=True)
    background_image = serializers.URLField(
        source='game.background_image',
        read_only=True,
    )

    class Meta:
        model = GameLog
        fields = ['title', 'background_image', 'status', 'rating']


class FeedGameSerializer(serializers.ModelSerializer):
    review_count = serializers.IntegerField(read_only=True)
    last_activity_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Game
        fields = [
            'external_id',
            'slug',
            'title',
            'background_image',
            'review_count',
            'last_activity_at',
        ]


class GameLogWriteSerializer(serializers.ModelSerializer):
    game = serializers.SlugRelatedField(
        slug_field='external_id',
        queryset=Game.objects.all(),
    )

    class Meta:
        model = GameLog
        fields = ['game', 'status', 'rating', 'review']
        validators = []

    def validate_game(self, game):
        if self.instance is not None and game.pk != self.instance.game_id:
            raise serializers.ValidationError(
                'You cannot change the video game for an existing review.'
            )
        return game


class CommentSerializer(serializers.ModelSerializer):
    user = serializers.SlugRelatedField(read_only=True, slug_field='username')

    class Meta:
        model = Comment
        fields = ['id', 'user', 'content', 'created_at', 'updated_at']
        read_only_fields = ['id', 'user', 'created_at', 'updated_at']