from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient, APITestCase

from .models import Friendship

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


class FriendsAPITests(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="alice",
            email="alice@example.com",
            password="StrongPass!234",
        )
        self.bob = User.objects.create_user(
            username="bob",
            email="bob@example.com",
            password="StrongPass!234",
        )
        self.carol = User.objects.create_user(
            username="carol",
            email="carol@example.com",
            password="StrongPass!234",
        )
        self.alice_client = self.make_client(self.alice)
        self.bob_client = self.make_client(self.bob)
        self.carol_client = self.make_client(self.carol)
        self.list_url = reverse("friends-list")
        self.request_url = reverse("friend-request")

    def make_client(self, user):
        token = Token.objects.create(user=user)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        return client

    def send_request(self, client=None, username="bob"):
        client = client or self.alice_client
        return client.post(self.request_url, {"username": username}, format="json")

    def test_friends_endpoints_require_authentication(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.get(self.list_url).status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(
            anonymous.post(self.request_url, {"username": "bob"}, format="json").status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_send_accept_and_list_friends_flow(self):
        sent = self.send_request()
        self.assertEqual(sent.status_code, status.HTTP_201_CREATED)
        self.assertEqual(sent.data["status"], Friendship.Status.PENDING)
        self.assertEqual(sent.data["user"]["username"], "bob")
        self.assertNotIn("email", sent.data["user"])
        friendship_id = sent.data["id"]

        alice_list = self.alice_client.get(self.list_url).data
        self.assertEqual(len(alice_list["outgoing"]), 1)
        self.assertEqual(len(alice_list["incoming"]), 0)
        self.assertEqual(len(alice_list["friends"]), 0)

        bob_list = self.bob_client.get(self.list_url).data
        self.assertEqual(len(bob_list["incoming"]), 1)
        self.assertEqual(bob_list["incoming"][0]["user"]["username"], "alice")
        self.assertEqual(len(bob_list["outgoing"]), 0)

        accepted = self.bob_client.post(reverse("friend-accept", args=[friendship_id]))
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)
        self.assertEqual(accepted.data["status"], Friendship.Status.ACCEPTED)
        self.assertIsNotNone(accepted.data["accepted_at"])

        alice_after = self.alice_client.get(self.list_url).data
        self.assertEqual(len(alice_after["friends"]), 1)
        self.assertEqual(alice_after["friends"][0]["user"]["username"], "bob")
        self.assertEqual(len(alice_after["outgoing"]), 0)

        again = self.bob_client.post(reverse("friend-accept", args=[friendship_id]))
        self.assertEqual(again.status_code, status.HTTP_400_BAD_REQUEST)

    def test_request_validation_errors(self):
        self.assertEqual(self.send_request(username="nobody").status_code, 400)
        self.assertEqual(self.send_request(username="alice").status_code, 400)
        self.assertEqual(self.send_request(username="   ").status_code, 400)

        self.send_request(username="bob")
        duplicate = self.send_request(username="bob")
        self.assertEqual(duplicate.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("username", duplicate.data)

        reverse_request = self.send_request(client=self.bob_client, username="alice")
        self.assertEqual(reverse_request.status_code, status.HTTP_400_BAD_REQUEST)

        friendship_id = Friendship.objects.get(from_user=self.alice, to_user=self.bob).pk
        self.bob_client.post(reverse("friend-accept", args=[friendship_id]))
        accepted_duplicate = self.send_request(username="bob")
        self.assertEqual(accepted_duplicate.status_code, status.HTTP_400_BAD_REQUEST)

        self.assertEqual(Friendship.objects.count(), 1)

    def test_decline_and_cancel_and_remove_friend(self):
        sent = self.send_request(username="bob")
        friendship_id = sent.data["id"]
        declined = self.bob_client.post(reverse("friend-decline", args=[friendship_id]))
        self.assertEqual(declined.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Friendship.objects.filter(pk=friendship_id).exists())

        sent = self.send_request(username="carol")
        cancelled = self.alice_client.delete(
            reverse("friend-detail", args=[sent.data["id"]])
        )
        self.assertEqual(cancelled.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Friendship.objects.filter(pk=sent.data["id"]).exists())

        sent = self.send_request(client=self.bob_client, username="carol")
        self.carol_client.post(reverse("friend-accept", args=[sent.data["id"]]))
        removed = self.carol_client.delete(reverse("friend-detail", args=[sent.data["id"]]))
        self.assertEqual(removed.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Friendship.objects.count(), 0)

    def test_only_recipient_can_accept_or_decline(self):
        sent = self.send_request(username="bob")
        friendship_id = sent.data["id"]

        self.assertEqual(
            self.alice_client.post(reverse("friend-accept", args=[friendship_id])).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.alice_client.post(reverse("friend-decline", args=[friendship_id])).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.carol_client.post(reverse("friend-accept", args=[friendship_id])).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.carol_client.delete(reverse("friend-detail", args=[friendship_id])).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertTrue(Friendship.objects.filter(pk=friendship_id).exists())
