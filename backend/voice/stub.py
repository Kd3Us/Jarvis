"""Stub voice provider (CTR-04, ``VOICE_STUB=1``): fixed transcription, short fixed WAV.

Lets the voice screen (VOI-02, VOI-05) be built without a provider. Nothing is written to
disk: the WAV is generated in memory, once. The API marks every answer ``stub: true``.
"""

from __future__ import annotations

import io
import math
import re
import struct
import wave
from functools import cache

from voice.contract import Speech, Timing, Transcript

STUB_TRANSCRIPT = "Transcription factice : la dictée n'est pas encore branchée."
STUB_RATE = 16_000
STUB_DURATION_MS = 600
STUB_FREQUENCY_HZ = 440
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")


@cache
def stub_wav() -> bytes:
    """0.6 s of a soft 440 Hz tone, mono 16-bit 16 kHz (about 19 KB)."""
    frames = STUB_RATE * STUB_DURATION_MS // 1000
    samples = (int(8000 * math.sin(2 * math.pi * STUB_FREQUENCY_HZ * i / STUB_RATE)) for i in range(frames))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(STUB_RATE)
        writer.writeframes(b"".join(struct.pack("<h", s) for s in samples))
    return buffer.getvalue()


def sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_END.split(text) if part.strip()]


def stub_timings(text: str, duration_ms: int) -> tuple[Timing, ...]:
    """One timing per sentence, the duration shared in proportion to the length."""
    parts = sentences(text) or [text]
    total = sum(len(part) for part in parts)
    timings, done = [], 0
    for part in parts:
        start = round(duration_ms * done / total)
        done += len(part)
        timings.append(Timing(text=part, start_ms=start, end_ms=round(duration_ms * done / total)))
    return tuple(timings)


class StubVoiceProvider:
    def transcribe(self, audio: bytes, mime_type: str, language: str) -> Transcript:
        return Transcript(text=STUB_TRANSCRIPT, language=language, duration_ms=None)

    def speak(self, text: str, voice: str, format: str) -> Speech:
        return Speech(audio=stub_wav(), format=format, voice=voice, duration_ms=STUB_DURATION_MS,
                      timings=stub_timings(text, STUB_DURATION_MS))
