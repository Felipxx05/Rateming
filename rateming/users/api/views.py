from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.db.models import OuterRef, Subquery
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from games.models import Game
from logs.models import GameLog
from notifications.models import Notification
from users.models import User
from users.api.serializers import (
    FavoriteGameSerializer,
    GameIdentifierInputSerializer,
    UserRegisterSerializer,
    UserProfileSerializer,
    UserSerializer,
    UserSummarySerializer,
    UserFavoriteGameSerializer,
    UserUpdateSerializer,
)

USER_REGISTER_REQUEST = openapi.Schema(
    type=openapi.TYPE_OBJECT,
    required=['username', 'password'],
    properties={
        'username': openapi.Schema(type=openapi.TYPE_STRING),
        'email': openapi.Schema(type=openapi.TYPE_STRING, format='email'),
        'password': openapi.Schema(type=openapi.TYPE_STRING, format='password'),
    },
    example={
        'username': 'gamer123',
        'email': 'gamer@example.com',
        'password': 'ExamplePassword123!',
    },
)

USER_UPDATE_REQUEST = openapi.Schema(
    type=openapi.TYPE_OBJECT,
    properties={
        'first_name': openapi.Schema(type=openapi.TYPE_STRING),
        'last_name': openapi.Schema(type=openapi.TYPE_STRING),
        'bio': openapi.Schema(type=openapi.TYPE_STRING),
        'avatar': openapi.Schema(
            type=openapi.TYPE_STRING,
            description='Optional image file; upload with multipart/form-data.',
        ),
    },
    example={
        'first_name': 'Alex',
        'last_name': 'Gamer',
        'bio': 'Fan de los videojuegos',
    },
)


class UserRegister(APIView):
    @swagger_auto_schema(
        request_body=USER_REGISTER_REQUEST,
        responses={200: UserRegisterSerializer},
        operation_description='Register a user account.',
    )
    def post(self, request):
        serializer = UserRegisterSerializer(data=request.data)
        
        if serializer.is_valid(raise_exception=True):
            serializer.save()
            return Response(serializer.data)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class UserView(APIView):
    permission_classes = [IsAuthenticated]
    
    @swagger_auto_schema(responses={200: UserSerializer})
    def get(self, request):
        serializer = UserSerializer(request.user)
        return Response(serializer.data)
    
    @swagger_auto_schema(
        request_body=USER_UPDATE_REQUEST,
        responses={200: UserSerializer},
    )
    def put(self, request):
        user = User.objects.get(id=request.user.id)
        serializer = UserUpdateSerializer(user, data=request.data)
        if serializer.is_valid(raise_exception=True):
            serializer.save()
            return Response(serializer.data)
    
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @swagger_auto_schema(
        request_body=USER_UPDATE_REQUEST,
        responses={200: UserSerializer},
    )
    def patch(self, request):
        serializer = UserUpdateSerializer(
            request.user,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request):
        request.user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

class UserDetailView(APIView):
    permission_classes = [AllowAny]

    @swagger_auto_schema(responses={200: UserProfileSerializer})
    def get(self, request, username):
        user = get_object_or_404(User, username=username)
        serializer = UserProfileSerializer(user)
        return Response(serializer.data)


class UserFollowingListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = UserSummarySerializer

    def get_queryset(self):
        user = get_object_or_404(User, username=self.kwargs['username'])
        return user.following.all().order_by('username')


class UserFollowersListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = UserSummarySerializer

    def get_queryset(self):
        user = get_object_or_404(User, username=self.kwargs['username'])
        return user.followers.all().order_by('username')


class UserFavoriteListView(APIView):
    def get_user(self):
        return get_object_or_404(User, username=self.kwargs['username'])

    @swagger_auto_schema(responses={200: UserFavoriteGameSerializer(many=True)})
    def get(self, request, username):
        user = self.get_user()
        user_ratings = GameLog.objects.filter(
            user=user,
            game_id=OuterRef('pk'),
        ).values('rating')[:1]
        games = user.favorite_games.annotate(
            user_rating=Subquery(user_ratings),
        ).order_by('title')
        return Response(UserFavoriteGameSerializer(games, many=True).data)


class FavoriteListView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        request_body=GameIdentifierInputSerializer,
        responses={
            201: FavoriteGameSerializer,
            200: FavoriteGameSerializer,
        },
        operation_description=(
            'Add a game to the authenticated user\'s favorites using its slug or '
            'external ID.'
        ),
    )
    def post(self, request):
        serializer = GameIdentifierInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        game = serializer.validated_data['game']
        already_favorite = request.user.favorite_games.filter(pk=game.pk).exists()
        request.user.favorite_games.add(game)
        response_status = (
            status.HTTP_200_OK
            if already_favorite
            else status.HTTP_201_CREATED
        )
        return Response(
            FavoriteGameSerializer(game).data,
            status=response_status,
        )


class FavoriteDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        responses={204: 'Favorite removed.'},
        operation_description=(
            'Remove a game from the authenticated user\'s favorites using its '
            'slug or external ID.'
        ),
    )
    def delete(self, request, game_identifier):
        if game_identifier.isdecimal():
            game = get_object_or_404(Game, external_id=int(game_identifier))
        else:
            game = get_object_or_404(Game, slug=game_identifier)
        request.user.favorite_games.remove(game)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserBacklogListView(APIView):
    permission_classes = [AllowAny]

    @swagger_auto_schema(responses={200: FavoriteGameSerializer(many=True)})
    def get(self, request, username):
        user = get_object_or_404(User, username=username)
        games = user.backlog_games.all().order_by('title')
        return Response(FavoriteGameSerializer(games, many=True).data)


class BacklogListView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        request_body=GameIdentifierInputSerializer,
        responses={
            201: FavoriteGameSerializer,
            200: FavoriteGameSerializer,
        },
        operation_description=(
            'Add a game to the authenticated user\'s backlog using its slug or '
            'external ID. A game can be added even if it has already been played.'
        ),
    )
    def post(self, request):
        serializer = GameIdentifierInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        game = serializer.validated_data['game']
        already_in_backlog = request.user.backlog_games.filter(pk=game.pk).exists()
        request.user.backlog_games.add(game)
        response_status = (
            status.HTTP_200_OK
            if already_in_backlog
            else status.HTTP_201_CREATED
        )
        return Response(
            FavoriteGameSerializer(game).data,
            status=response_status,
        )


class BacklogDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        responses={204: 'Game removed from backlog.'},
        operation_description=(
            'Remove a game from the authenticated user\'s backlog using its slug '
            'or external ID.'
        ),
    )
    def delete(self, request, game_identifier):
        if game_identifier.isdecimal():
            game = get_object_or_404(Game, external_id=int(game_identifier))
        else:
            game = get_object_or_404(Game, slug=game_identifier)
        request.user.backlog_games.remove(game)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserFollowView(APIView):
    permission_classes = [IsAuthenticated]

    @swagger_auto_schema(
        responses={
            204: 'Followed successfully.',
            400: 'You cannot follow yourself.',
        },
        operation_description='Follow the user identified by username. No request body is required.',
    )
    def post(self, request, username):
        user = get_object_or_404(User, username=username)
        if user == request.user:
            return Response(
                {'detail': 'You cannot follow yourself.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        already_following = request.user.following.filter(pk=user.pk).exists()
        request.user.following.add(user)
        if not already_following:
            Notification.objects.create(
                recipient=user,
                actor=request.user,
                notification_type=Notification.Type.FOLLOW,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @swagger_auto_schema(
        responses={
            204: 'Unfollowed successfully.',
            400: 'You cannot unfollow yourself.',
        },
        operation_description='Unfollow the user identified by username. No request body is required.',
    )
    def delete(self, request, username):
        user = get_object_or_404(User, username=username)
        if user == request.user:
            return Response(
                {'detail': 'You cannot unfollow yourself.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        request.user.following.remove(user)
        return Response(status=status.HTTP_204_NO_CONTENT)