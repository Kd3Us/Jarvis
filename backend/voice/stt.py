"""Dictation (VOI-01): French transcription with the model of the ``dictee`` role, on Together.

``POST /v1/audio/transcriptions`` (multipart/form-data), as documented on
https://docs.together.ai/reference/audio-transcriptions: ``file``, ``model``, ``language`` (English when it
is absent, so always sent) and ``response_format=verbose_json``, the only format that gives the duration.

The body is built in memory: the audio never touches the disk. The text goes back to the screen, which shows
it before it is sent to the chat (VOI-02). It is empty when the model heard nothing.
"""

from __future__ import annotations

import json
import math
import os
import secrets
import unicodedata

from config import PROVIDER_TOGETHER, REPO_ROOT, ROLE_DICTATION, model_for
from providers.errors import ProviderError

from voice.contract import AUDIO_MP4, AUDIO_OGG, AUDIO_WAV, AUDIO_WEBM, Transcript
from voice.together_http import TogetherAudio

TRANSCRIPTIONS_URL = "https://api.together.ai/v1/audio/transcriptions"
RESPONSE_FORMAT = "verbose_json"
MAX_ANSWER_BYTES = 1024 * 1024
# The reference lists the accepted extensions and types, not which one the service reads: both are sent
FILE_NAMES = {AUDIO_WAV: "dictee.wav", AUDIO_WEBM: "dictee.webm", AUDIO_OGG: "dictee.ogg", AUDIO_MP4: "dictee.m4a"}


def multipart_body(fields: dict[str, str], file_name: str, mime_type: str, audio: bytes) -> tuple[bytes, str]:
    """``(body, content type)`` of a form with one file, whose separator is not in the audio."""
    separator = f"echo-{secrets.token_hex(16)}"
    while separator.encode("ascii") in audio:
        separator = f"echo-{secrets.token_hex(16)}"
    parts = [f'--{separator}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
             for name, value in fields.items()]
    parts.append(f'--{separator}\r\nContent-Disposition: form-data; name="file"; filename="{file_name}"\r\n'
                 f"Content-Type: {mime_type}\r\n\r\n")
    body = "".join(parts).encode("utf-8") + audio + f"\r\n--{separator}--\r\n".encode("ascii")
    return body, f"multipart/form-data; boundary={separator}"


def _one_line(text: str) -> str:
    """The text on one line, without the control characters the chat refuses."""
    return " ".join("".join(" " if unicodedata.category(c) == "Cc" else c for c in text).split())


def _duration_ms(seconds: object) -> int | None:
    if isinstance(seconds, bool) or not isinstance(seconds, int | float):
        return None
    return round(seconds * 1000) if math.isfinite(seconds) and seconds >= 0 else None


def read_answer(data: bytes, language: str) -> Transcript:
    """The transcription, or ``ProviderError`` when the answer is not the documented one."""
    try:
        answer = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ProviderError("réponse illisible") from None
    if not isinstance(answer, dict) or not isinstance(answer.get("text"), str):
        raise ProviderError("réponse sans texte")
    return Transcript(text=_one_line(answer["text"]), language=language, duration_ms=_duration_ms(answer.get("duration")))


class TogetherTranscriber:
    """The ``transcribe`` half of ``VoiceProvider``."""

    def __init__(self, client: TogetherAudio, model: str) -> None:
        self._client = client
        self.model = model

    def transcribe(self, audio: bytes, mime_type: str, language: str) -> Transcript:
        fields = {"model": self.model, "language": language, "response_format": RESPONSE_FORMAT}
        body, content_type = multipart_body(fields, FILE_NAMES[mime_type], mime_type, audio)
        return read_answer(
            self._client.post(TRANSCRIPTIONS_URL, body, content_type, "application/json", MAX_ANSWER_BYTES), language)


def build_transcriber() -> TogetherTranscriber:
    """The dictation of the application, from the .env (read at each call, never over the environment).

    Always Together, even when ``LLM_PROVIDER`` is ``groq``: the voice models are there.
    """
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
    return TogetherTranscriber(TogetherAudio(os.getenv("TOGETHER_API_KEY")), model_for(ROLE_DICTATION, PROVIDER_TOGETHER))
