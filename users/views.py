from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import LoginSerializer, RegisterSerializer, TokenSerializer, UserSerializer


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
