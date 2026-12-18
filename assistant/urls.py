from django.urls import path

from .views import AssistantSpeechView

urlpatterns = [
    path("speech/", AssistantSpeechView.as_view(), name="assistant-speech"),
]
