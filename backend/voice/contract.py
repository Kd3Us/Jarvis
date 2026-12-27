"""Voice contract (CTR-04): limits, results and the provider interface.

The real providers (VOI-01 transcription, VOI-03 speech, with ``health()`` and the fallback
order) implement ``VoiceProvider``; the stub (``voice.stub``) implements it for development.
Audio and texts stay in memory: never on disk (else through ``services.temp_files``), never logged.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Any, Protocol

MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_AUDIO_MS = 60_000
MAX_SPEAK_CHARS = 5000
MAX_SPEAK_BYTES = 32 * 1024
LANGUAGE = "fr"   # VOI-01: French forced, no other language accepted

# Accepted upload types (compared without parameters such as ``;codecs=opus``)
AUDIO_WAV, AUDIO_WEBM, AUDIO_OGG, AUDIO_MP4 = "audio/wav", "audio/webm", "audio/ogg", "audio/mp4"
AUDIO_MEDIA_TYPES: tuple[str, ...] = (AUDIO_WAV, AUDIO_WEBM, AUDIO_OGG, AUDIO_MP4)
# Speech formats -> MIME type of the returned audio
SPEECH_FORMATS: dict[str, str] = {"wav": AUDIO_WAV}
DEFAULT_SPEECH_FORMAT = "wav"

_ALLOWED_CONTROL_CHARS = {"\n", "\t"}


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str
    duration_ms: int | None   # None: unknown (the API then returns its own measure, if any)


@dataclass(frozen=True)
class Timing:
    text: str
    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class Speech:
    audio: bytes
    format: str
    voice: str
    duration_ms: int
    timings: tuple[Timing, ...]


class VoiceProvider(Protocol):
    def transcribe(self, audio: bytes, mime_type: str, language: str) -> Transcript: ...

    def speak(self, text: str, voice: str, format: str) -> Speech: ...


def check_speak_text(text: Any) -> str:
    """The text without surrounding spaces, or ValueError with a readable reason (French)."""
    if not isinstance(text, str):
        raise ValueError("Le texte à lire doit être un texte.")  # noqa: TRY004 - contract: invalid = ValueError
    text = text.strip()
    if not text:
        raise ValueError("Aucun texte à lire.")
    if len(text) > MAX_SPEAK_CHARS:
        raise ValueError(f"Texte trop long : {MAX_SPEAK_CHARS} caractères au plus ({len(text)} reçus).")
    if any(unicodedata.category(c) == "Cc" and c not in _ALLOWED_CONTROL_CHARS for c in text):
        raise ValueError("Le texte contient un caractère invisible non autorisé.")
    return text
