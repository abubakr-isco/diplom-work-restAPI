from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Friendship

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    """Безопасное представление пользователя: без пароля и служебных полей."""

    class Meta:
        model = User
        fields = ("id", "username", "email", "date_joined")
        read_only_fields = fields


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    class Meta:
        model = User
        fields = ("id", "username", "email", "password")
        read_only_fields = ("id",)
        extra_kwargs = {
            "email": {"required": False, "allow_blank": True},
        }

    def validate(self, attrs):
        user = User(username=attrs.get("username", ""), email=attrs.get("email", ""))
        try:
            validate_password(attrs["password"], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["username"],
            email=validated_data.get("email", ""),
            password=validated_data["password"],
        )


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get("request"),
            username=attrs["username"],
            password=attrs["password"],
        )
        if user is None:
            raise serializers.ValidationError("Неверный логин или пароль.")
        attrs["user"] = user
        return attrs


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField(read_only=True)


class PublicUserSerializer(serializers.ModelSerializer):
    """Публичные данные пользователя для списка друзей и лидерборда (без email)."""

    class Meta:
        model = User
        fields = ("id", "username", "date_joined")
        read_only_fields = fields


class FriendshipSerializer(serializers.ModelSerializer):
    """Дружба или заявка: в поле user — второй участник относительно текущего пользователя."""

    user = serializers.SerializerMethodField()

    class Meta:
        model = Friendship
        fields = ("id", "user", "status", "created_at", "accepted_at")
        read_only_fields = fields

    @extend_schema_field(PublicUserSerializer)
    def get_user(self, obj):
        request = self.context.get("request")
        other = obj.other_user(request.user) if request is not None else obj.to_user
        return PublicUserSerializer(other).data


class FriendsListSerializer(serializers.Serializer):
    friends = FriendshipSerializer(many=True)
    incoming = FriendshipSerializer(many=True)
    outgoing = FriendshipSerializer(many=True)


class FriendRequestCreateSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)

    def validate(self, attrs):
        username = attrs.get("username", "").strip()
        if not username:
            raise serializers.ValidationError({"username": "Введите имя пользователя."})

        request = self.context["request"]
        target = User.objects.filter(username=username).first()
        if target is None:
            raise serializers.ValidationError(
                {"username": "Пользователь с таким именем не найден."}
            )
        if target.pk == request.user.pk:
            raise serializers.ValidationError({"username": "Нельзя добавить себя в друзья."})

        existing = Friendship.objects.filter(
            Q(from_user=request.user, to_user=target)
            | Q(from_user=target, to_user=request.user)
        ).first()
        if existing is not None:
            if existing.status == Friendship.Status.ACCEPTED:
                message = "Вы уже друзья с этим пользователем."
            elif existing.from_user_id == request.user.pk:
                message = "Заявка уже отправлена и ждёт ответа."
            else:
                message = "Этот пользователь уже отправил вам заявку — примите её."
            raise serializers.ValidationError({"username": message})

        attrs["username"] = username
        attrs["target"] = target
        return attrs
