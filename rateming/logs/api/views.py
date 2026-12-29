import hashlib
import json
from datetime import timedelta

from django.core.cache import cache
from django.core.serializers.json import DjangoJSONEncoder
from django.shortcuts import get_object_or_404
from django.db.models import Count, Max
from django.utils import timezone
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import (
    SAFE_METHODS,
    AllowAny,
    BasePermission,
    IsAuthenticated,
    IsAuthenticatedOrReadOnly,
)
from rest_framework.response import Response
from rest_framework.views import APIView

from games.models import Game
from logs.api.pagination import FeedPagination
from logs.api.serializers import (
    FeedGameSerializer,
    CommentSerializer,
    GameLogReadSerializer,
    GameLogWriteSerializer,
    UserGameSerializer,
)
from logs.feed_cache import FEED_CACHE_TIMEOUT, FEED_CACHE_VERSION_KEY
from logs.models import Comment, GameLog
from notifications.models import Notification
from users.models import User

GAME_LOG_CREATE_REQUEST = openapi.Schema(
    type=openapi.TYPE_OBJECT,
    required=['game'],
    properties={
        'game': openapi.Schema(
            type=openapi.TYPE_STRING,
            description=(
                'Game slug or RAWG external game ID. Numeric strings and numbers '
                'are treated as external IDs.'
            ),
        ),
        'status': openapi.Schema(
            type=openapi.TYPE_STRING,
            enum=list(GameLog.Status.values),
        ),
        'rating': openapi.Schema(
            type=openapi.TYPE_NUMBER,
            minimum=0.5,
            maximum=5,
            description='Optional rating in half-star increments.',
        ),
        'review': openapi.Schema(type=openapi.TYPE_STRING),
    },
    example={
        'game': 'the-witcher-3-wild-hunt',
        'status': 'completed',
        'rating': 4.5,
        'review': 'Una gran experiencia.',
    },
)

GAME_LOG_PATCH_REQUEST = openapi.Schema(
    type=openapi.TYPE_OBJECT,
    properties={
        'status': openapi.Schema(
            type=openapi.TYPE_STRING,
            enum=list(GameLog.Status.values),
        ),
        'rating': openapi.Schema(
            type=openapi.TYPE_NUMBER,
            minimum=0.5,
            maximum=5,
            description='Optional rating in half-star increments.',
        ),
        'review': openapi.Schema(type=openapi.TYPE_STRING),
    },
    example={
        'status': 'completed',
        'rating': 4.5,
        'review': 'Una gran experiencia.',
    },
)


class UserGameLogListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = GameLogReadSerializer

    def get_queryset(self):
        user = get_object_or_404(User, username=self.kwargs['username'])
        queryset = GameLog.objects.filter(
            user=user
        ).select_related('user', 'game').annotate(
            likes_count=Count('likes', distinct=True),
            comments_count=Count('comments', distinct=True),
        )
        log_status = self.request.query_params.get('status')

        if log_status:
            if log_status not in GameLog.Status.values:
                raise ValidationError({
                    'status': f'Choose one of: {", ".join(GameLog.Status.values)}.'
                })
            queryset = queryset.filter(status=log_status)

        return queryset


class UserGamesListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = UserGameSerializer

    def get_queryset(self):
        user = get_object_or_404(User, username=self.kwargs['username'])
        return GameLog.objects.filter(
            user=user,
            status__in=[
                GameLog.Status.PLAYING,
                GameLog.Status.COMPLETED,
                GameLog.Status.ABANDONED,
            ],
        ).select_related('game')


class GameGameLogListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = GameLogReadSerializer

    def get_queryset(self):
        game = get_object_or_404(
            Game,
            slug=self.kwargs['game_slug'],
        )
        return GameLog.objects.filter(
            game=game
        ).select_related('user', 'game').annotate(
            likes_count=Count('likes', distinct=True),
            comments_count=Count('comments', distinct=True),
        )


class UserGameLogDetailView(APIView):
    permission_classes = [AllowAny]

    @swagger_auto_schema(
        responses={200: GameLogReadSerializer},
        operation_description=(
            'Return a specific user\'s review for a game identified by slug.'
        ),
    )
    def get(self, request, username, game_slug):
        game_log = get_object_or_404(
            GameLog.objects.select_related('user', 'game').annotate(
                likes_count=Count('likes', distinct=True),
                comments_count=Count('comments', distinct=True),
            ),
            user__username=username,
            game__slug=game_slug,
        )
        return Response(GameLogReadSerializer(game_log).data)


class FeedCacheMixin:
    def list(self, request, *args, **kwargs):
        version = cache.get(FEED_CACHE_VERSION_KEY, 1)
        path_hash = hashlib.sha256(
            request.get_full_path().encode('utf-8')
        ).hexdigest()
        cache_key = f'feed:{version}:{path_hash}'
        cached_data = cache.get(cache_key)
        if cached_data is not None:
            return Response(json.loads(cached_data))

        response = super().list(request, *args, **kwargs)
        if response.status_code == 200:
            cache.set(
                cache_key,
                json.dumps(response.data, cls=DjangoJSONEncoder),
                timeout=FEED_CACHE_TIMEOUT,
            )
        return response


class FeedReviewListView(FeedCacheMixin, generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = GameLogReadSerializer
    pagination_class = FeedPagination

    def get_queryset(self):
        week_ago = timezone.now() - timedelta(days=7)
        sort = self.request.query_params.get('sort', 'popular')
        queryset = GameLog.objects.filter(
            created_at__gte=week_ago,
        ).select_related('user', 'game').annotate(
            likes_count=Count('likes', distinct=True),
            comments_count=Count('comments', distinct=True),
        )

        if sort == 'latest':
            return queryset.order_by('-created_at', '-id')
        if sort == 'popular':
            return queryset.order_by('-likes_count', '-created_at', '-id')

        raise ValidationError({
            'sort': 'Choose either "latest" or "popular".'
        })


class FollowingReviewListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = GameLogReadSerializer
    pagination_class = FeedPagination

    def get_queryset(self):
        return GameLog.objects.filter(
            user__in=self.request.user.following.all(),
        ).select_related('user', 'game').annotate(
            likes_count=Count('likes', distinct=True),
            comments_count=Count('comments', distinct=True),
        ).order_by('-created_at', '-id')


class FeedGameListView(FeedCacheMixin, generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = FeedGameSerializer
    pagination_class = FeedPagination

    def get_queryset(self):
        week_ago = timezone.now() - timedelta(days=7)
        return Game.objects.filter(
            logs__created_at__gte=week_ago,
        ).annotate(
            review_count=Count('logs', distinct=True),
            last_activity_at=Max('logs__created_at'),
        ).order_by(
            '-review_count',
            '-last_activity_at',
            'title',
        )


class GameLogCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        request_body=GAME_LOG_CREATE_REQUEST,
        responses={
            200: GameLogReadSerializer,
            201: GameLogReadSerializer,
        },
        operation_description=(
            'Create a game log or update the authenticated user\'s existing log '
            'for the same game.'
        ),
    )
    def post(self, request):
        serializer = GameLogWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data.copy()
        game = data.pop('game')

        game_log, created = GameLog.objects.update_or_create(
            user=request.user,
            game=game,
            defaults=data,
        )
        if game_log.status == GameLog.Status.COMPLETED:
            request.user.backlog_games.remove(game)
        response_serializer = GameLogReadSerializer(game_log)
        response_status = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response(response_serializer.data, status=response_status)


class GameLogDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_owned_log(self, request, log_id):
        game_log = get_object_or_404(
            GameLog.objects.select_related('game'),
            pk=log_id,
        )
        if game_log.user_id != request.user.id:
            raise PermissionDenied('Solo puedes modificar tus propias reseñas.')
        return game_log

    @swagger_auto_schema(
        request_body=GAME_LOG_PATCH_REQUEST,
        responses={200: GameLogReadSerializer},
        operation_description='Partially update your own game log.',
    )
    def patch(self, request, log_id):
        game_log = self.get_owned_log(request, log_id)
        serializer = GameLogWriteSerializer(
            game_log,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        game_log = serializer.save()
        if game_log.status == GameLog.Status.COMPLETED:
            request.user.backlog_games.remove(game_log.game)
        return Response(GameLogReadSerializer(game_log).data)

    def delete(self, request, log_id):
        game_log = self.get_owned_log(request, log_id)
        game_log.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class GameLogLikeView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        responses={
            200: openapi.Response(
                'Like added.',
                examples={'application/json': {'likes_count': 1}},
            )
        },
        operation_description='Like this review. No request body is required.',
    )
    def post(self, request, log_id):
        game_log = get_object_or_404(GameLog, pk=log_id)
        already_liked = game_log.likes.filter(pk=request.user.pk).exists()
        game_log.likes.add(request.user)
        if not already_liked and game_log.user_id != request.user.pk:
            Notification.objects.create(
                recipient=game_log.user,
                actor=request.user,
                notification_type=Notification.Type.LIKE,
                game_log=game_log,
            )
        return Response({'likes_count': game_log.likes.count()})

    @swagger_auto_schema(
        responses={
            200: openapi.Response(
                'Like removed.',
                examples={'application/json': {'likes_count': 0}},
            )
        },
        operation_description='Remove your like. No request body is required.',
    )
    def delete(self, request, log_id):
        game_log = get_object_or_404(GameLog, pk=log_id)
        game_log.likes.remove(request.user)
        return Response({'likes_count': game_log.likes.count()})


class CommentListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    serializer_class = CommentSerializer

    def get_game_log(self):
        return get_object_or_404(GameLog, pk=self.kwargs['log_id'])

    def get_queryset(self):
        game_log = self.get_game_log()
        return Comment.objects.filter(
            game_log=game_log,
        ).select_related('user')

    def perform_create(self, serializer):
        game_log = self.get_game_log()
        comment = serializer.save(game_log=game_log, user=self.request.user)
        if game_log.user_id != self.request.user.pk:
            Notification.objects.create(
                recipient=game_log.user,
                actor=self.request.user,
                notification_type=Notification.Type.COMMENT,
                game_log=game_log,
                comment=comment,
            )


class IsCommentOwnerOrReadOnly(BasePermission):
    def has_object_permission(self, request, view, obj):
        return request.method in SAFE_METHODS or obj.user_id == request.user.id


class CommentDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly, IsCommentOwnerOrReadOnly]
    serializer_class = CommentSerializer
    queryset = Comment.objects.select_related('user', 'game_log')
    lookup_url_kwarg = 'comment_id'