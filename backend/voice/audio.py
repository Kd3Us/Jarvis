"""Checks of an uploaded audio, in memory (CTR-04): declared type, first bytes, WAV duration.

The WAV duration is computed from the bytes really received after the ``data`` chunk header,
never from the size the header announces (it may lie).
"""

from __future__ import annotations

import struct

from voice.contract import (
    AUDIO_MEDIA_TYPES,
    AUDIO_MP4,
    AUDIO_OGG,
    AUDIO_WAV,
    AUDIO_WEBM,
)


class AudioFormatError(ValueError):
    """The audio is not what its type announces, or its header cannot be read."""


def media_type(content_type: str) -> str:
    """``audio/webm;codecs=opus`` -> ``audio/webm`` (type only, lower case)."""
    return content_type.split(";", 1)[0].strip().lower()


def is_accepted_type(mime_type: str) -> bool:
    return mime_type in AUDIO_MEDIA_TYPES


def matches_type(data: bytes, mime_type: str) -> bool:
    """The first bytes are those of ``mime_type``."""
    if mime_type == AUDIO_WAV:
        return data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    if mime_type == AUDIO_WEBM:
        return data[:4] == b"\x1a\x45\xdf\xa3"   # EBML
    if mime_type == AUDIO_OGG:
        return data[:4] == b"OggS"
    if mime_type == AUDIO_MP4:
        return data[4:8] == b"ftyp"
    return False


def _read_format(data: bytes, start: int, size: int) -> tuple[int, int]:
    """``(frame rate, bytes per frame)`` of a ``fmt `` chunk."""
    if size < 16 or start + 16 > len(data):
        raise AudioFormatError("en-tête WAV illisible")
    _codec, channels, rate, _byte_rate, block_align = struct.unpack_from("<HHIIH", data, start)
    if channels == 0 or rate == 0 or block_align == 0:
        raise AudioFormatError("en-tête WAV illisible")
    return rate, block_align


def wav_duration_ms(data: bytes) -> int:
    """Duration of a WAV from the bytes really received. AudioFormatError if unreadable."""
    if not matches_type(data, AUDIO_WAV):
        raise AudioFormatError("pas un fichier WAV")
    position = 12
    audio_format: tuple[int, int] | None = None
    while position + 8 <= len(data):
        chunk_id = data[position:position + 4]
        (size,) = struct.unpack_from("<I", data, position + 4)
        body = position + 8
        if chunk_id == b"fmt ":
            audio_format = _read_format(data, body, size)
        elif chunk_id == b"data":
            if audio_format is None:
                raise AudioFormatError("en-tête WAV illisible")
            rate, block_align = audio_format
            frames = (len(data) - body) // block_align   # bytes received, not the announced size
            return round(frames * 1000 / rate)
        position = body + size + (size & 1)
    raise AudioFormatError("en-tête WAV illisible")
