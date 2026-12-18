"""Нейросетевая озвучка ответов голосового помощника.

Основной голос — нейроголос Microsoft Svetlana через edge-tts (естественное
звучание). Сервис edge-tts иногда отвечает медленно или обрывает соединение,
поэтому параллельно запускается запасной голос Google Translate TTS: если
edge-tts не успел за EDGE_PREFERENCE_TIMEOUT, берётся быстрый запасной вариант.
Готовое mp3-аудио кешируется в памяти процесса.
"""

import asyncio
import hashlib
import urllib.parse
import urllib.request

from django.core.cache import cache

try:  # пакет необязателен: без него фронтенд озвучивает ответы браузерным голосом
    import edge_tts
except ImportError:  # pragma: no cover - зависит от окружения
    edge_tts = None

ASSISTANT_VOICES = {
    "svetlana": "ru-RU-SvetlanaNeural",
    "dariya": "ru-RU-DariyaNeural",
    "dmitry": "ru-RU-DmitryNeural",
}
DEFAULT_VOICE = "svetlana"
MAX_TEXT_LENGTH = 600
SYNTHESIS_TIMEOUT = 25
EDGE_PREFERENCE_TIMEOUT = 2.5
GOOGLE_TTS_URL = "https://translate.google.com/translate_tts"
GOOGLE_CHUNK_LIMIT = 180
GOOGLE_TIMEOUT = 8
CACHE_TTL = 60 * 60 * 24


class SpeechError(Exception):
    """Ошибка синтеза речи: неверные данные или сервис недоступен."""


def normalize_speech_text(text: str) -> str:
    return " ".join(str(text or "").split())


def split_for_tts(text: str, limit: int = GOOGLE_CHUNK_LIMIT) -> list[str]:
    """Делит текст на куски не длиннее limit символов по словам."""
    chunks: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > limit:
            chunks.append(current)
            current = word
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


async def _synthesize_edge(text: str, voice: str) -> bytes:
    communicate = edge_tts.Communicate(
        text,
        voice,
        connect_timeout=5,
        receive_timeout=10,
        max_retries=1,
    )
    chunks: list[bytes] = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


def _synthesize_google_sync(text: str) -> bytes:
    parts: list[bytes] = []
    for chunk in split_for_tts(text):
        params = urllib.parse.urlencode(
            {"ie": "UTF-8", "client": "tw-ob", "tl": "ru", "q": chunk}
        )
        request = urllib.request.Request(
            f"{GOOGLE_TTS_URL}?{params}",
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
                )
            },
        )
        with urllib.request.urlopen(request, timeout=GOOGLE_TIMEOUT) as response:
            if response.status != 200:
                raise RuntimeError(f"Google TTS response {response.status}")
            data = response.read()
        if not data:
            raise RuntimeError("Google TTS returned empty audio")
        parts.append(data)
    return b"".join(parts)


async def _synthesize(text: str, voice: str) -> bytes:
    edge_task = asyncio.create_task(_synthesize_edge(text, voice))
    google_task = asyncio.create_task(asyncio.to_thread(_synthesize_google_sync, text))
    try:
        try:
            audio = await asyncio.wait_for(
                asyncio.shield(edge_task), timeout=EDGE_PREFERENCE_TIMEOUT
            )
            if audio:
                return audio
        except Exception:
            pass  # edge-tts не успел или упал — пробуем запасной голос

        try:
            audio = await asyncio.wait_for(google_task, timeout=GOOGLE_TIMEOUT + 7)
            if audio:
                return audio
        except Exception:
            pass

        # Запасной вариант тоже не сработал — дожидаемся edge-tts до конца.
        audio = await edge_task
        if audio:
            return audio
        raise SpeechError("Сервис озвучки вернул пустой ответ.")
    finally:
        for task in (edge_task, google_task):
            if not task.done():
                task.cancel()
        await asyncio.gather(edge_task, google_task, return_exceptions=True)


def synthesize_speech(text: str, voice_key: str = DEFAULT_VOICE) -> bytes:
    """Возвращает mp3-аудио для текста или выбрасывает SpeechError."""
    clean_text = normalize_speech_text(text)
    if not clean_text:
        raise SpeechError("Текст для озвучки не может быть пустым.")
    if len(clean_text) > MAX_TEXT_LENGTH:
        raise SpeechError(f"Текст для озвучки длиннее {MAX_TEXT_LENGTH} символов.")

    voice = ASSISTANT_VOICES.get(voice_key)
    if voice is None:
        raise SpeechError("Неизвестный голос.")
    if edge_tts is None:
        raise SpeechError("Сервис озвучки не установлен на сервере.")

    cache_key = "assistant_tts:" + hashlib.sha256(
        f"{voice}\n{clean_text}".encode("utf-8")
    ).hexdigest()
    cached = cache.get(cache_key)
    if cached:
        return cached

    try:
        audio = asyncio.run(
            asyncio.wait_for(_synthesize(clean_text, voice), timeout=SYNTHESIS_TIMEOUT)
        )
    except SpeechError:
        raise
    except Exception as exc:  # сеть, таймаут, блокировка сервиса
        raise SpeechError("Сервис озвучки временно недоступен.") from exc

    if not audio:
        raise SpeechError("Сервис озвучки вернул пустой ответ.")

    cache.set(cache_key, audio, CACHE_TTL)
    return audio
