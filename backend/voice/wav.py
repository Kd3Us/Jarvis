"""The sound of one spoken part (VOI-03): 16-bit mono WAV read, joined and written in memory.

The sizes announced in a header are not trusted: a service that writes the header before the sound does not
know them. The bytes really received count, like for the dictation (``voice.audio``).
"""

from __future__ import annotations

import io
import struct
import wave
from dataclasses import dataclass

from providers.errors import ProviderError

SAMPLE_BYTES = 2
RATES = range(8_000, 192_001)   # samples per second a sound can have; another value is a broken header
_PCM, _EXTENSIBLE = 1, 0xFFFE


@dataclass(frozen=True)
class Sound:
    rate: int       # samples per second
    frames: bytes   # 16-bit mono samples

    @property
    def samples(self) -> int:
        return len(self.frames) // SAMPLE_BYTES


def _rate_of(chunk: bytes) -> int:
    if len(chunk) < 16:
        raise ProviderError("en-tête audio illisible")
    codec, channels, rate, _byte_rate, _align, bits = struct.unpack_from("<HHIIHH", chunk)
    if codec not in (_PCM, _EXTENSIBLE) or channels != 1 or bits != 8 * SAMPLE_BYTES or rate not in RATES:
        raise ProviderError("format audio inattendu")
    return rate


def read_wav(data: bytes) -> Sound:
    """``ProviderError`` when ``data`` is not a 16-bit mono WAV with at least one sample."""
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ProviderError("réponse sans audio")
    position, rate = 12, 0
    while position + 8 <= len(data):
        name, (size,) = data[position:position + 4], struct.unpack_from("<I", data, position + 4)
        body = position + 8
        if name == b"fmt ":
            rate = _rate_of(data[body:body + size])
        elif name == b"data" and rate:
            end = body + size if 0 < size <= len(data) - body else len(data)
            frames = data[body:end - (end - body) % SAMPLE_BYTES]
            if frames:
                return Sound(rate, frames)
            break
        position = body + size + (size & 1)
    raise ProviderError("réponse sans audio")


def build_wav(rate: int, frames: bytes) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(SAMPLE_BYTES)
        writer.setframerate(rate)
        writer.writeframes(frames)
    return buffer.getvalue()
