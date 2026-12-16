from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

User = get_user_model()


class AuthAPITests(APITestCase):
    def setUp(self):
        self.register_url = reverse("users:register")
        self.login_url = reverse("users:login")
        self.logout_url = reverse("users:logout")
        self.me_url = reverse("users:me")

    def register(self, username="alice", password="StrongPass!234", email="alice@example.com"):
        return self.client.post(
            self.register_url,
            {"username": username, "email": email, "password": password},
            format="json",
        )

    def login(self, username="alice", password="StrongPass!234"):
        return self.client.post(
            self.login_url,
            {"username": username, "password": password},
            format="json",
        )

    def test_register_creates_user_with_hashed_password(self):
        response = self.register()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(username="alice")
        self.assertNotEqual(user.password, "StrongPass!234")
        self.assertTrue(user.check_password("StrongPass!234"))
        self.assertEqual(response.data["username"], "alice")
        self.assertEqual(response.data["email"], "alice@example.com")
        self.assertNotIn("password", response.data)

    def test_register_rejects_duplicate_username(self):
        self.register()
        response = self.register(email="second@example.com")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", response.data)

    def test_register_rejects_weak_password(self):
        response = self.register(password="12345678")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)

    def test_login_returns_token(self):
        self.register()
        response = self.login()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("token", response.data)
        self.assertTrue(Token.objects.filter(key=response.data["token"]).exists())

    def test_login_with_wrong_credentials_returns_400(self):
        self.register()

        wrong_password = self.login(password="WrongPass!999")
        unknown_user = self.login(username="nobody")

        self.assertEqual(wrong_password.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(unknown_user.status_code, status.HTTP_400_BAD_REQUEST)

    def test_me_requires_token_and_hides_password(self):
        self.register()

        anonymous = self.client.get(self.me_url)
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)

        token = self.login().data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        response = self.client.get(self.me_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "alice")
        self.assertNotIn("password", response.data)

    def test_invalid_token_returns_401(self):
        self.client.credentials(HTTP_AUTHORIZATION="Token not-a-real-token")
        response = self.client.get(self.me_url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_deletes_token(self):
        self.register()
        token = self.login().data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")

        response = self.client.post(self.logout_url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Token.objects.filter(key=token).exists())
        self.assertEqual(self.client.get(self.me_url).status_code, status.HTTP_401_UNAUTHORIZED)
