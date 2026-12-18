from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .speech import (
    ASSISTANT_VOICES,
    DEFAULT_VOICE,
    MAX_TEXT_LENGTH,
    SpeechError,
    synthesize_speech,
)


class SpeechRequestSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=MAX_TEXT_LENGTH, trim_whitespace=True)
    voice = serializers.ChoiceField(
        choices=list(ASSISTANT_VOICES),
        default=DEFAULT_VOICE,
        required=False,
    )


class AssistantSpeechView(APIView):
    """Озвучивает ответ голосового помощника нейроголосом (mp3)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Голосовой помощник"],
        summary="Озвучить текст ответа помощника",
        request=SpeechRequestSerializer,
        responses={
            (200, "audio/mpeg"): OpenApiTypes.BINARY,
            400: OpenApiTypes.OBJECT,
            503: OpenApiTypes.OBJECT,
        },
    )
    def post(self, request):
        serializer = SpeechRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            audio = synthesize_speech(data["text"], data.get("voice", DEFAULT_VOICE))
        except SpeechError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        response = HttpResponse(audio, content_type="audio/mpeg")
        response["Content-Length"] = str(len(audio))
        response["Cache-Control"] = "private, max-age=86400"
        return response
