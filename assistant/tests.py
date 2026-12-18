from unittest.mock import AsyncMock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient, APITestCase

from . import speech
from .speech import (
    ASSISTANT_VOICES,
    MAX_TEXT_LENGTH,
    SpeechError,
    normalize_speech_text,
    split_for_tts,
    synthesize_speech,
)

User = get_user_model()


class SpeechServiceTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_normalize_collapses_spaces(self):
        self.assertEqual(normalize_speech_text("  Привет,   мир!\n"), "Привет, мир!")
        self.assertEqual(normalize_speech_text(None), "")

    def test_split_for_tts_keeps_chunks_under_limit(self):
        text = "Слово " * 80
        chunks = split_for_tts(text.strip(), limit=50)

        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 50 for chunk in chunks))
        self.assertEqual(" ".join(chunks), text.strip())

    def test_split_for_tts_single_short_text(self):
        self.assertEqual(split_for_tts("Привет, мир!"), ["Привет, мир!"])
        self.assertEqual(split_for_tts(""), [])

    def test_empty_text_raises(self):
        with self.assertRaises(SpeechError):
            synthesize_speech("   ")

    def test_too_long_text_raises(self):
        with self.assertRaises(SpeechError):
            synthesize_speech("а" * (MAX_TEXT_LENGTH + 1))

    def test_unknown_voice_raises(self):
        with self.assertRaises(SpeechError):
            synthesize_speech("Привет", "unknown")

    @patch.object(speech, "_synthesize", new_callable=AsyncMock)
    def test_synthesis_is_cached(self, synthesize):
        synthesize.return_value = b"mp3-bytes"

        first = synthesize_speech("Привет, мир!")
        second = synthesize_speech("Привет,   мир!")

        self.assertEqual(first, b"mp3-bytes")
        self.assertEqual(second, b"mp3-bytes")
        self.assertEqual(synthesize.await_count, 1)
        synthesize.assert_awaited_once_with("Привет, мир!", ASSISTANT_VOICES["svetlana"])

    @patch.object(speech, "_synthesize", new_callable=AsyncMock)
    def test_different_voices_are_cached_separately(self, synthesize):
        synthesize.return_value = b"mp3-bytes"

        synthesize_speech("Привет", "svetlana")
        synthesize_speech("Привет", "dmitry")

        self.assertEqual(synthesize.await_count, 2)

    @patch.object(speech, "_synthesize", new_callable=AsyncMock)
    def test_service_failure_becomes_speech_error(self, synthesize):
        synthesize.side_effect = RuntimeError("network down")

        with self.assertRaises(SpeechError):
            synthesize_speech("Привет")

    @patch.object(speech, "_synthesize", new_callable=AsyncMock)
    def test_empty_audio_is_not_cached(self, synthesize):
        synthesize.return_value = b""

        with self.assertRaises(SpeechError):
            synthesize_speech("Привет")

        self.assertEqual(cache.get(cache_key_for("Привет", "svetlana")), None)

    @patch.object(speech, "edge_tts", None)
    def test_missing_edge_tts_raises(self):
        with self.assertRaises(SpeechError):
            synthesize_speech("Привет")


def cache_key_for(text, voice_key):
    import hashlib

    return "assistant_tts:" + hashlib.sha256(
        f"{ASSISTANT_VOICES[voice_key]}\n{text}".encode("utf-8")
    ).hexdigest()


class AssistantSpeechViewTests(APITestCase):
    url = "/api/assistant/speech/"

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="alice", password="StrongPass!234")
        self.token = Token.objects.create(user=self.user)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def test_requires_authentication(self):
        anonymous = APIClient()
        response = anonymous.post(self.url, {"text": "Привет"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    @patch("assistant.views.synthesize_speech", return_value=b"ID3fake-mp3")
    def test_returns_audio_mpeg(self, synthesize):
        response = self.client.post(self.url, {"text": "Привет, мир!"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "audio/mpeg")
        self.assertEqual(response.content, b"ID3fake-mp3")
        self.assertEqual(response["Content-Length"], str(len(b"ID3fake-mp3")))
        synthesize.assert_called_once_with("Привет, мир!", "svetlana")

    @patch("assistant.views.synthesize_speech", return_value=b"audio")
    def test_accepts_voice(self, synthesize):
        response = self.client.post(
            self.url, {"text": "Привет", "voice": "dmitry"}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        synthesize.assert_called_once_with("Привет", "dmitry")

    def test_validation_errors(self):
        empty = self.client.post(self.url, {"text": "   "}, format="json")
        too_long = self.client.post(
            self.url, {"text": "а" * (MAX_TEXT_LENGTH + 1)}, format="json"
        )
        bad_voice = self.client.post(
            self.url, {"text": "Привет", "voice": "robot"}, format="json"
        )

        self.assertEqual(empty.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(too_long.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(bad_voice.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("assistant.views.synthesize_speech", side_effect=SpeechError("Сервис недоступен"))
    def test_service_error_returns_503(self, synthesize):
        response = self.client.post(self.url, {"text": "Привет"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertIn("detail", response.data)
