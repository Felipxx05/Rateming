from rest_framework import serializers
from games.models import Game
from users.models import User

class UserRegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'password']
        
    def create(self, valided_data):
        password = valided_data.pop('password', None)
        instance = self.Meta.model(**valided_data)
        if password is not None:
            instance.set_password(password)
        instance.save()
        return instance
        
class UserSerializer(serializers.ModelSerializer):
    followers_count = serializers.IntegerField(
        source='followers.count',
        read_only=True,
    )
    following_count = serializers.IntegerField(
        source='following.count',
        read_only=True,
    )

    class Meta:
        model = User
        fields = [
            'id',
            'username',
            'bio',
            'avatar',
            'email',
            'first_name',
            'last_name',
            'followers_count',
            'following_count',
        ]
        

class UserProfileSerializer(serializers.ModelSerializer):
    followers_count = serializers.IntegerField(
        source='followers.count',
        read_only=True,
    )
    following_count = serializers.IntegerField(
        source='following.count',
        read_only=True,
    )

    class Meta:
        model = User
        fields = [
            'id',
            'username',
            'bio',
            'avatar',
            'first_name',
            'last_name',
            'followers_count',
            'following_count',
        ]


class UserSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'bio', 'avatar']


class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'bio', 'avatar']


class FavoriteGameSerializer(serializers.ModelSerializer):
    class Meta:
        model = Game
        fields = ['external_id', 'slug', 'title', 'background_image']


class FavoriteGameInputSerializer(serializers.Serializer):
    game = serializers.SlugRelatedField(
        slug_field='external_id',
        queryset=Game.objects.all(),
    )