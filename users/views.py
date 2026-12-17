from django.db.models import Q
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Friendship
from .serializers import (
    FriendRequestCreateSerializer,
    FriendsListSerializer,
    FriendshipSerializer,
    LoginSerializer,
    RegisterSerializer,
    TokenSerializer,
    UserSerializer,
)


class RegisterView(APIView):
    """POST /api/auth/register/ — регистрация нового пользователя."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Аккаунт"],
        summary="Регистрация",
        request=RegisterSerializer,
        responses={201: UserSerializer},
    )
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    """POST /api/auth/login/ — вход и получение токена."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Аккаунт"],
        summary="Вход",
        request=LoginSerializer,
        responses={200: TokenSerializer},
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        token, _ = Token.objects.get_or_create(user=user)
        return Response(TokenSerializer({"token": token.key}).data, status=status.HTTP_200_OK)


class LogoutView(APIView):
    """POST /api/auth/logout/ — удаление текущего токена."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Аккаунт"],
        summary="Выход",
        request=None,
        responses={204: None},
    )
    def post(self, request):
        if request.auth is not None:
            request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """GET /api/auth/me/ — данные текущего пользователя."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Аккаунт"],
        summary="Текущий пользователь",
        responses={200: UserSerializer},
    )
    def get(self, request):
        return Response(UserSerializer(request.user).data, status=status.HTTP_200_OK)


class FriendsListView(APIView):
    """GET /api/friends/ — друзья, входящие и исходящие заявки."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Друзья"],
        summary="Мои друзья и заявки",
        responses={200: FriendsListSerializer},
    )
    def get(self, request):
        friendships = list(
            Friendship.objects.filter(Q(from_user=request.user) | Q(to_user=request.user))
            .select_related("from_user", "to_user")
        )
        friends = [item for item in friendships if item.status == Friendship.Status.ACCEPTED]
        incoming = [
            item
            for item in friendships
            if item.status == Friendship.Status.PENDING and item.to_user_id == request.user.pk
        ]
        outgoing = [
            item
            for item in friendships
            if item.status == Friendship.Status.PENDING and item.from_user_id == request.user.pk
        ]
        payload = {"friends": friends, "incoming": incoming, "outgoing": outgoing}
        return Response(
            FriendsListSerializer(payload, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )


class FriendRequestView(APIView):
    """POST /api/friends/request/ — отправить заявку в друзья по username."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Друзья"],
        summary="Отправить заявку в друзья",
        request=FriendRequestCreateSerializer,
        responses={201: FriendshipSerializer, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request):
        serializer = FriendRequestCreateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        friendship = Friendship.objects.create(
            from_user=request.user,
            to_user=serializer.validated_data["target"],
        )
        return Response(
            FriendshipSerializer(friendship, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class FriendAcceptView(APIView):
    """POST /api/friends/{id}/accept/ — принять входящую заявку."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Друзья"],
        summary="Принять заявку в друзья",
        request=None,
        responses={
            200: FriendshipSerializer,
            400: OpenApiTypes.OBJECT,
            404: OpenApiTypes.OBJECT,
        },
    )
    def post(self, request, pk):
        friendship = (
            Friendship.objects.filter(pk=pk)
            .select_related("from_user", "to_user")
            .first()
        )
        if friendship is None or request.user.pk not in (
            friendship.from_user_id,
            friendship.to_user_id,
        ):
            return Response(
                {"detail": "Заявка не найдена."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if friendship.status != Friendship.Status.PENDING:
            return Response(
                {"detail": "Заявка уже обработана."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if friendship.to_user_id != request.user.pk:
            return Response(
                {"detail": "Принять заявку может только получатель."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        friendship.status = Friendship.Status.ACCEPTED
        friendship.accepted_at = timezone.now()
        friendship.save(update_fields=["status", "accepted_at"])
        return Response(
            FriendshipSerializer(friendship, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )


class FriendDeclineView(APIView):
    """POST /api/friends/{id}/decline/ — отклонить входящую заявку."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Друзья"],
        summary="Отклонить заявку в друзья",
        request=None,
        responses={
            204: None,
            400: OpenApiTypes.OBJECT,
            404: OpenApiTypes.OBJECT,
        },
    )
    def post(self, request, pk):
        friendship = Friendship.objects.filter(pk=pk).first()
        if friendship is None or request.user.pk not in (
            friendship.from_user_id,
            friendship.to_user_id,
        ):
            return Response(
                {"detail": "Заявка не найдена."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if (
            friendship.status != Friendship.Status.PENDING
            or friendship.to_user_id != request.user.pk
        ):
            return Response(
                {"detail": "Отклонить можно только входящую ожидающую заявку."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        friendship.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FriendshipDeleteView(APIView):
    """DELETE /api/friends/{id}/ — удалить друга или отменить свою заявку."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Друзья"],
        summary="Удалить друга или отменить заявку",
        request=None,
        responses={204: None, 404: OpenApiTypes.OBJECT},
    )
    def delete(self, request, pk):
        friendship = Friendship.objects.filter(pk=pk).first()
        if friendship is None or request.user.pk not in (
            friendship.from_user_id,
            friendship.to_user_id,
        ):
            return Response(
                {"detail": "Запись не найдена."},
                status=status.HTTP_404_NOT_FOUND,
            )
        friendship.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
