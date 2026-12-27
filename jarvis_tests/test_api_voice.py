"""CTR-04: voice API contract and stub endpoints. Fake providers only: no key, no network.

- ``POST /api/voice/transcribe``: raw audio body (``audio/wav``, ``audio/webm``, ``audio/ogg``,
  ``audio/mp4``; parameters such as ``;codecs=opus`` ignored), optional ``?language=fr``
  -> ``{text, language, duration_ms, stub}``. 10 MB and 60 s at most.
- ``POST /api/voice/speak``: ``{"text", "voice"?, "format"?}`` (JSON, 32 KB at most, text 1 to
  5 000 characters) -> ``{audio (base64), format, mime_type, voice, duration_ms, timings, stub}``.
- ``VOICE_STUB=1``: fixed transcription and short fixed WAV, ``stub: true``. Otherwise the
  injected ``voice_provider_factory`` (``create_app``) or, without one, ``501 not_implemented``
  before the body is read: never a fake transcription.
- ``POST /api/analysis/chat`` accepts ``spoken`` (boolean) and returns it.
- Neither audio, transcription, text to speak nor base64 in the logs; nothing written to disk.
"""

from __future__ import annotations

import base64
import importlib
import io
import json
import logging
import os
import struct
import tempfile
import wave
from pathlib import Path

import pytest
from api import create_app
from fastapi.testclient import TestClient
from providers.errors import ProviderConnectionError, ProviderHTTPError, ProviderTimeout
from test_api import (
    BASE_URL,
    ECHO,
    error_code,
    no_real_client,  # noqa: F401 - autouse fixture: no Groq client, no .env
    post,
)
from test_api_chat import CHAT, QUESTION, ready

ROOT = Path(__file__).resolve().parents[1]
TRANSCRIBE = "/api/voice/transcribe"
SPEAK = "/api/voice/speak"
MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_AUDIO_MS = 60_000
MAX_SPEAK_CHARS = 5000
MAX_SPEAK_BYTES = 32 * 1024
DEFAULT_VOICE = "ff_siwis"
SPEAK_KEYS = {"audio", "format", "mime_type", "voice", "duration_ms", "timings", "stub"}
TRANSCRIBE_KEYS = {"text", "language", "duration_ms", "stub"}

# Sentences that must never reach a log line
SPOKEN_SENTENCE = "Phrase témoin Zorbaliq à ne jamais journaliser."
HEARD_SENTENCE = "Transcription témoin Quivarelle à ne jamais journaliser."

WEBM_BYTES = b"\x1a\x45\xdf\xa3" + b"\x00" * 64
OGG_BYTES = b"OggS" + b"\x00" * 64
MP4_BYTES = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
PDF_BYTES = b"%PDF-1.4\n%fake\n" + b"\x00" * 64


# --- helpers ----------------------------------------------------------------------------------


def make_wav(seconds: float, rate: int = 8000, declared_data_bytes: int | None = None) -> bytes:
    """Mono 8-bit WAV of silence. ``declared_data_bytes`` rewrites the size of the data chunk
    announced in the header (a lying header); the bytes really sent do not change."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(1)
        writer.setframerate(rate)
        writer.writeframes(b"\x80" * int(seconds * rate))
    data = bytearray(buffer.getvalue())
    if declared_data_bytes is not None:
        position = data.index(b"data") + 4
        data[position:position + 4] = struct.pack("<I", declared_data_bytes)
    return bytes(data)


def voice_contract():
    """``voice.contract``, imported here so each test fails on its own while it is missing."""
    return importlib.import_module("voice.contract")


class FakeVoiceProvider:
    """Records each call; returns fixed results or raises ``error``."""

    def __init__(self, error: Exception | None = None):
        self.error = error
        self.transcribe_calls: list[dict] = []
        self.speak_calls: list[dict] = []

    def transcribe(self, audio: bytes, mime_type: str, language: str):
        self.transcribe_calls.append({"audio": audio, "mime_type": mime_type, "language": language})
        if self.error is not None:
            raise self.error
        return voice_contract().Transcript(text=HEARD_SENTENCE, language=language, duration_ms=1234)

    def speak(self, text: str, voice: str, format: str):
        self.speak_calls.append({"text": text, "voice": voice, "format": format})
        if self.error is not None:
            raise self.error
        contract = voice_contract()
        return contract.Speech(audio=b"FAKEAUDIO", format=format, voice=voice, duration_ms=800,
                               timings=(contract.Timing(text=text, start_ms=0, end_ms=800),))


class CountingVoiceFactory:
    def __init__(self, provider: FakeVoiceProvider | None = None, error: Exception | None = None):
        self.provider = provider or FakeVoiceProvider()
        self.error = error
        self.calls = 0

    def __call__(self) -> FakeVoiceProvider:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.provider


def voice_client(factory: CountingVoiceFactory | None = None) -> TestClient:
    if factory is None:
        return TestClient(create_app(llm_factory=lambda: None), base_url=BASE_URL)
    return TestClient(create_app(llm_factory=lambda: None, voice_provider_factory=factory), base_url=BASE_URL)


def transcribe(client: TestClient, data: bytes, content_type: str | None = "audio/wav", query: str = ""):
    headers = dict(ECHO)
    if content_type is not None:
        headers["Content-Type"] = content_type
    return client.post(TRANSCRIBE + query, content=data, headers=headers)


def speak(client: TestClient, body, content_type: str = "application/json"):
    data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
    return client.post(SPEAK, content=data, headers={**ECHO, "Content-Type": content_type})


@pytest.fixture
def stub_on(monkeypatch):
    monkeypatch.setenv("VOICE_STUB", "1")


@pytest.fixture
def stub_off(monkeypatch):
    monkeypatch.delenv("VOICE_STUB", raising=False)


# --- stub: transcription ----------------------------------------------------------------------


@pytest.mark.contract
def test_stub_transcribes_a_wav_into_the_fixed_text(stub_on):
    response = transcribe(voice_client(), make_wav(1.5))
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == TRANSCRIBE_KEYS
    assert body["stub"] is True
    assert body["language"] == "fr"
    assert body["duration_ms"] == 1500
    assert isinstance(body["text"], str) and "factice" in body["text"].lower()


@pytest.mark.contract
def test_stub_text_is_fixed_whatever_the_audio(stub_on):
    client = voice_client()
    first = transcribe(client, make_wav(1)).json()["text"]
    second = transcribe(client, make_wav(3)).json()["text"]
    assert first == second


@pytest.mark.contract
@pytest.mark.parametrize(("content_type", "data"), [
    ("audio/webm", WEBM_BYTES),
    ("audio/webm;codecs=opus", WEBM_BYTES),
    ("audio/webm; codecs=opus", WEBM_BYTES),
    ("AUDIO/WEBM;codecs=opus", WEBM_BYTES),
    ("audio/ogg;codecs=opus", OGG_BYTES),
    ("audio/mp4", MP4_BYTES),
    ("audio/wav", make_wav(0.5)),
], ids=["webm", "webm-opus", "webm-space-opus", "webm-upper", "ogg-opus", "mp4", "wav"])
def test_stub_accepts_the_browser_formats_whatever_the_parameters(stub_on, content_type, data):
    response = transcribe(voice_client(), data, content_type)
    assert response.status_code == 200, response.text
    assert response.json()["stub"] is True


@pytest.mark.contract
@pytest.mark.parametrize(("content_type", "data"), [("audio/webm;codecs=opus", WEBM_BYTES),
                                                    ("audio/ogg", OGG_BYTES), ("audio/mp4", MP4_BYTES)],
                         ids=["webm-opus", "ogg", "mp4"])
def test_stub_gives_no_duration_for_a_compressed_format(stub_on, content_type, data):
    assert transcribe(voice_client(), data, content_type).json()["duration_ms"] is None


@pytest.mark.contract
def test_language_fr_is_accepted_and_returned(stub_on):
    response = transcribe(voice_client(), make_wav(1), query="?language=fr")
    assert response.status_code == 200, response.text
    assert response.json()["language"] == "fr"


@pytest.mark.contract
@pytest.mark.parametrize("language", ["en", "FR", "français", "", "f"])
def test_any_other_language_is_refused(stub_on, language):
    # VOI-01 forces French: the contract accepts no other language
    response = transcribe(voice_client(), make_wav(1), query=f"?language={language}")
    assert response.status_code == 400
    assert error_code(response) == "invalid_request"


# --- stub: speech -----------------------------------------------------------------------------


def decoded_wav(body: dict) -> tuple[bytes, int]:
    audio = base64.b64decode(body["audio"], validate=True)
    with wave.open(io.BytesIO(audio), "rb") as reader:
        duration_ms = round(reader.getnframes() * 1000 / reader.getframerate())
    return audio, duration_ms


@pytest.mark.contract
def test_stub_speaks_a_short_fixed_wav(stub_on):
    response = speak(voice_client(), {"text": "Bonjour. Voici la réponse."})
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == SPEAK_KEYS
    assert body["stub"] is True
    assert body["format"] == "wav" and body["mime_type"] == "audio/wav"
    assert body["voice"] == DEFAULT_VOICE
    audio, duration_ms = decoded_wav(body)
    assert audio[:4] == b"RIFF" and audio[8:12] == b"WAVE"
    assert 0 < duration_ms < 1000
    assert abs(body["duration_ms"] - duration_ms) <= 1


@pytest.mark.contract
def test_stub_timings_are_ordered_and_inside_the_audio(stub_on):
    body = speak(voice_client(), {"text": "Bonjour. Voici la réponse."}).json()
    timings = body["timings"]
    assert timings
    previous_end = 0
    for timing in timings:
        assert set(timing) == {"text", "start_ms", "end_ms"}
        assert isinstance(timing["text"], str) and timing["text"]
        assert previous_end <= timing["start_ms"] <= timing["end_ms"] <= body["duration_ms"]
        previous_end = timing["end_ms"]


@pytest.mark.contract
def test_stub_audio_is_the_same_whatever_the_text(stub_on):
    client = voice_client()
    first = speak(client, {"text": "Un."}).json()["audio"]
    second = speak(client, {"text": "Deux phrases. Bien différentes."}).json()["audio"]
    assert first == second


@pytest.mark.contract
def test_stub_accepts_the_configured_voice_and_wav(stub_on):
    response = speak(voice_client(), {"text": "Bonjour.", "voice": DEFAULT_VOICE, "format": "wav"})
    assert response.status_code == 200, response.text


@pytest.mark.contract
def test_stub_accepts_json_with_a_charset(stub_on):
    response = speak(voice_client(), {"text": "Bonjour."}, "application/json; charset=utf-8")
    assert response.status_code == 200, response.text


# --- VOICE_STUB not enabled -------------------------------------------------------------------


@pytest.mark.contract
@pytest.mark.parametrize("value", [None, "", "0", "true", "oui", "yes"])
def test_without_the_stub_and_without_provider_both_routes_answer_501(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("VOICE_STUB", raising=False)
    else:
        monkeypatch.setenv("VOICE_STUB", value)
    client = voice_client()
    heard = transcribe(client, make_wav(1))
    spoken = speak(client, {"text": "Bonjour."})
    for response in (heard, spoken):
        assert response.status_code == 501
        assert error_code(response) == "not_implemented"
        assert set(response.json()) == {"error"}   # never a text or an audio
        assert response.json()["error"]["message"]


@pytest.mark.security
def test_without_the_stub_the_audio_is_not_even_read(stub_off):
    # 501 comes before the size check: the body is never read
    response = transcribe(voice_client(), b"\x00" * (MAX_AUDIO_BYTES + 1))
    assert response.status_code == 501


@pytest.mark.contract
def test_the_stub_wins_over_an_injected_provider(stub_on):
    factory = CountingVoiceFactory()
    body = transcribe(voice_client(factory), make_wav(1)).json()
    assert body["stub"] is True
    assert factory.calls == 0


# --- injected provider (the seam of VOI-01 and VOI-03) ----------------------------------------


@pytest.mark.contract
def test_a_provider_transcription_is_marked_as_not_stub(stub_off):
    factory = CountingVoiceFactory()
    response = transcribe(voice_client(factory), WEBM_BYTES, "audio/webm;codecs=opus")
    assert response.status_code == 200, response.text
    assert response.json() == {"text": HEARD_SENTENCE, "language": "fr", "duration_ms": 1234, "stub": False}
    call = factory.provider.transcribe_calls[0]
    assert call == {"audio": WEBM_BYTES, "mime_type": "audio/webm", "language": "fr"}


@pytest.mark.contract
def test_a_provider_speech_is_marked_as_not_stub(stub_off):
    factory = CountingVoiceFactory()
    response = speak(voice_client(factory), {"text": "Bonjour."})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["stub"] is False
    assert base64.b64decode(body["audio"]) == b"FAKEAUDIO"
    assert body["timings"] == [{"text": "Bonjour.", "start_ms": 0, "end_ms": 800}]
    assert factory.provider.speak_calls == [{"text": "Bonjour.", "voice": DEFAULT_VOICE, "format": "wav"}]


PROVIDER_ERRORS = [
    (ProviderHTTPError(429), 429, "rate_limited"),
    (ProviderTimeout("total"), 504, "timeout"),
    (ProviderConnectionError("dns"), 503, "provider_unavailable"),
    (ProviderHTTPError(401), 502, "provider_error"),
    (ProviderHTTPError(402), 502, "provider_error"),
    (RuntimeError("boom"), 500, "internal_error"),
]
PROVIDER_ERROR_IDS = ["429", "timeout", "connection", "401", "402", "unexpected"]


@pytest.mark.contract
@pytest.mark.parametrize(("error", "status", "code"), PROVIDER_ERRORS, ids=PROVIDER_ERROR_IDS)
def test_provider_errors_of_the_transcription_are_translated(stub_off, error, status, code):
    response = transcribe(voice_client(CountingVoiceFactory(FakeVoiceProvider(error))), make_wav(1))
    assert response.status_code == status
    assert error_code(response) == code
    assert "boom" not in response.text and "Traceback" not in response.text


@pytest.mark.contract
@pytest.mark.parametrize(("error", "status", "code"), PROVIDER_ERRORS, ids=PROVIDER_ERROR_IDS)
def test_provider_errors_of_the_speech_are_translated(stub_off, error, status, code):
    response = speak(voice_client(CountingVoiceFactory(FakeVoiceProvider(error))), {"text": "Bonjour."})
    assert response.status_code == status
    assert error_code(response) == code
    assert "boom" not in response.text and "Traceback" not in response.text


@pytest.mark.contract
def test_a_provider_that_cannot_be_built_gives_setup_error(stub_off):
    factory = CountingVoiceFactory(error=ValueError("STT model missing"))
    response = transcribe(voice_client(factory), make_wav(1))
    assert response.status_code == 503
    assert error_code(response) == "setup_error"


@pytest.mark.security
def test_a_refused_audio_never_reaches_the_provider(stub_off):
    factory = CountingVoiceFactory()
    client = voice_client(factory)
    transcribe(client, PDF_BYTES, "audio/wav")
    transcribe(client, make_wav(61))
    transcribe(client, b"")
    assert factory.provider.transcribe_calls == []


# --- size, type and duration ------------------------------------------------------------------


@pytest.mark.security
def test_audio_over_10_mb_is_refused(stub_on):
    data = make_wav(0.1) + b"\x80" * MAX_AUDIO_BYTES
    response = transcribe(voice_client(), data)
    assert response.status_code == 413
    assert error_code(response) == "payload_too_large"


@pytest.mark.security
def test_audio_over_10_mb_without_content_length_is_refused(stub_on):
    def chunks():
        yield make_wav(0.1)
        for _ in range(11):
            yield b"\x80" * (1024 * 1024)

    response = voice_client().post(TRANSCRIBE, content=chunks(), headers={**ECHO, "Content-Type": "audio/wav"})
    assert response.status_code == 413
    assert error_code(response) == "payload_too_large"


@pytest.mark.security
@pytest.mark.parametrize("content_type", [None, "application/octet-stream", "audio/mpeg", "audio/x-wav",
                                          "video/webm", "text/plain", "application/pdf"])
def test_a_type_outside_the_list_is_refused(stub_on, content_type):
    response = transcribe(voice_client(), make_wav(1), content_type)
    assert response.status_code == 415
    assert error_code(response) == "unsupported_media_type"


@pytest.mark.security
@pytest.mark.parametrize(("content_type", "data"), [
    ("audio/wav", PDF_BYTES),
    ("audio/wav", WEBM_BYTES),
    ("audio/webm", make_wav(1)),
    ("audio/webm;codecs=opus", OGG_BYTES),
    ("audio/ogg", WEBM_BYTES),
    ("audio/mp4", PDF_BYTES),
    ("audio/wav", b"RIFF\x00\x00\x00\x00WAVE"),            # no fmt nor data chunk
    ("audio/wav", make_wav(1)[:30]),                         # header cut
], ids=["pdf-as-wav", "webm-as-wav", "wav-as-webm", "ogg-as-webm", "webm-as-ogg", "pdf-as-mp4",
        "wav-without-chunks", "wav-header-cut"])
def test_a_content_that_lies_about_its_type_is_refused(stub_on, content_type, data):
    response = transcribe(voice_client(), data, content_type)
    assert response.status_code == 415
    assert error_code(response) == "unsupported_media_type"


@pytest.mark.contract
def test_an_empty_audio_is_refused(stub_on):
    response = transcribe(voice_client(), b"")
    assert response.status_code == 400
    assert error_code(response) == "invalid_request"


@pytest.mark.contract
def test_a_wav_over_60_seconds_is_refused(stub_on):
    response = transcribe(voice_client(), make_wav(61))
    assert response.status_code == 422
    assert error_code(response) == "audio_too_long"


@pytest.mark.contract
def test_a_wav_of_exactly_60_seconds_is_accepted(stub_on):
    response = transcribe(voice_client(), make_wav(60))
    assert response.status_code == 200, response.text
    assert response.json()["duration_ms"] == MAX_AUDIO_MS


@pytest.mark.security
def test_a_header_announcing_1_second_for_61_seconds_of_data_is_refused(stub_on):
    data = make_wav(61, declared_data_bytes=8000)
    response = transcribe(voice_client(), data)
    assert response.status_code == 422
    assert error_code(response) == "audio_too_long"


@pytest.mark.security
def test_a_header_announcing_61_seconds_for_1_second_of_data_is_measured_on_the_bytes(stub_on):
    data = make_wav(1, declared_data_bytes=61 * 8000)
    response = transcribe(voice_client(), data)
    assert response.status_code == 200, response.text
    assert response.json()["duration_ms"] == 1000


# --- speech request checks --------------------------------------------------------------------


@pytest.mark.contract
@pytest.mark.parametrize("body", [
    {"text": ""},
    {"text": "   \n "},
    {"text": "x" * (MAX_SPEAK_CHARS + 1)},
    {"text": "Bonjour\x00"},
    {"text": 12},
    {"text": None},
    {},
    {"text": "Bonjour.", "voice": "af_bella"},
    {"text": "Bonjour.", "voice": 3},
    {"text": "Bonjour.", "format": "mp3"},
    {"text": "Bonjour.", "format": "WAV "},
    ["Bonjour."],
], ids=["empty", "blank", "too-long", "control-char", "number", "null", "no-text", "other-voice",
        "voice-number", "mp3", "format-spaces", "array"])
def test_an_invalid_speech_request_is_refused(stub_on, body):
    response = speak(voice_client(), body)
    assert response.status_code == 400
    assert error_code(response) == "invalid_request"


@pytest.mark.contract
def test_a_speech_request_that_is_not_json_is_refused(stub_on):
    response = speak(voice_client(), b"{not json")
    assert response.status_code == 400
    assert error_code(response) == "invalid_request"


@pytest.mark.contract
def test_a_speech_request_with_another_type_is_refused(stub_on):
    response = speak(voice_client(), {"text": "Bonjour."}, "text/plain")
    assert response.status_code == 415
    assert error_code(response) == "unsupported_media_type"


@pytest.mark.contract
def test_5000_characters_with_accents_and_line_breaks_are_accepted(stub_on):
    text = ("é" * 99 + "\n") * (MAX_SPEAK_CHARS // 100)
    assert len(text) == MAX_SPEAK_CHARS
    response = speak(voice_client(), {"text": text})
    assert response.status_code == 200, response.text


@pytest.mark.security
def test_a_speech_body_over_32_kb_is_refused(stub_on):
    body = json.dumps({"text": "Bonjour.", "padding": "x" * MAX_SPEAK_BYTES}).encode("utf-8")
    response = speak(voice_client(), body)
    assert response.status_code == 413
    assert error_code(response) == "payload_too_large"


# --- local guard (existing rules apply to the voice routes) -----------------------------------


@pytest.mark.security
@pytest.mark.parametrize("path", [TRANSCRIBE, SPEAK])
def test_the_voice_routes_need_the_echo_header(stub_on, path):
    response = voice_client().post(path, content=make_wav(1), headers={"Content-Type": "audio/wav"})
    assert response.status_code == 403
    assert error_code(response) == "missing_header"


@pytest.mark.contract
@pytest.mark.parametrize("path", [TRANSCRIBE, SPEAK])
def test_the_voice_routes_accept_only_post(stub_on, path):
    response = voice_client().get(path)
    assert response.status_code == 405


# --- privacy: logs and disk -------------------------------------------------------------------


@pytest.mark.security
def test_no_audio_text_or_transcription_in_the_logs(stub_off, caplog):
    caplog.set_level(logging.DEBUG)
    factory = CountingVoiceFactory()
    client = voice_client(factory)
    wav = make_wav(1)
    assert transcribe(client, wav).status_code == 200
    speech = speak(client, {"text": SPOKEN_SENTENCE})
    assert speech.status_code == 200
    logged = caplog.text + " ".join(repr(record.args) for record in caplog.records)
    assert HEARD_SENTENCE not in logged and "Quivarelle" not in logged
    assert SPOKEN_SENTENCE not in logged and "Zorbaliq" not in logged
    assert speech.json()["audio"][:16] not in logged
    assert "FAKEAUDIO" not in logged and base64.b64encode(wav)[:16].decode() not in logged
    assert "voice_transcribe" in caplog.text and "voice_speak" in caplog.text


@pytest.mark.security
def test_no_text_in_the_logs_when_the_provider_fails(stub_off, caplog):
    caplog.set_level(logging.DEBUG)
    error = RuntimeError(SPOKEN_SENTENCE)   # an error that would echo the text
    speak(voice_client(CountingVoiceFactory(FakeVoiceProvider(error))), {"text": SPOKEN_SENTENCE})
    assert "Zorbaliq" not in caplog.text


@pytest.mark.security
def test_no_stub_text_in_the_logs(stub_on, caplog):
    caplog.set_level(logging.DEBUG)
    client = voice_client()
    text = transcribe(client, make_wav(1)).json()["text"]
    speak(client, {"text": SPOKEN_SENTENCE})
    assert text not in caplog.text
    assert "Zorbaliq" not in caplog.text


@pytest.mark.security
def test_nothing_is_written_to_the_temporary_folder(stub_on, monkeypatch, tmp_path):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    client = voice_client()
    transcribe(client, make_wav(1))
    transcribe(client, WEBM_BYTES, "audio/webm;codecs=opus")
    transcribe(client, PDF_BYTES, "audio/wav")
    speak(client, {"text": "Bonjour."})
    assert os.listdir(tmp_path) == []


# --- spoken flag of the chat ------------------------------------------------------------------


@pytest.mark.contract
def test_a_spoken_question_is_returned_as_spoken():
    response = post(ready(), CHAT, json={"question": QUESTION, "spoken": True})
    assert response.status_code == 200, response.text
    assert response.json()["spoken"] is True


@pytest.mark.contract
@pytest.mark.parametrize("body", [{"question": QUESTION}, {"question": QUESTION, "spoken": False}])
def test_a_typed_question_is_returned_as_not_spoken(body):
    response = post(ready(), CHAT, json=body)
    assert response.status_code == 200, response.text
    assert response.json()["spoken"] is False


@pytest.mark.contract
@pytest.mark.parametrize("spoken", ["oui", "true", 1, 0, None, []])
def test_spoken_must_be_a_boolean(spoken):
    response = post(ready(), CHAT, json={"question": QUESTION, "spoken": spoken})
    assert response.status_code == 400
    assert error_code(response) == "invalid_request"


# --- documents --------------------------------------------------------------------------------

VOICE_HEADING = "# Voice API (CTR-04)"
V2_HEADING = "# Analysis contract v2 (CTR-02)"


def voice_section() -> str:
    text = (ROOT / "docs" / "API_CONTRACT.md").read_text(encoding="utf-8")
    assert VOICE_HEADING in text, f"section « {VOICE_HEADING} » absente de API_CONTRACT.md"
    assert text.index(VOICE_HEADING) < text.index(V2_HEADING), "la section voix doit précéder CTR-02"
    return text.split(VOICE_HEADING, 1)[1].split(V2_HEADING, 1)[0]


@pytest.mark.contract
def test_the_contract_documents_the_routes_and_the_stub():
    section = voice_section()
    for item in ("POST /api/voice/transcribe", "POST /api/voice/speak", "VOICE_STUB", "`stub`",
                 "`spoken`", "`duration_ms`", "`timings`", "audio/webm", "codecs=opus", "10 MB",
                 "60 s", "5 000", "TempFileManager"):
        assert item in section, item


@pytest.mark.contract
def test_the_contract_lists_the_voice_error_codes():
    section = voice_section()
    for code in ("rate_limited", "timeout", "unsupported_media_type", "audio_too_long", "payload_too_large",
                 "not_implemented", "invalid_request", "provider_error", "provider_unavailable", "setup_error"):
        assert f"`{code}`" in section, code


@pytest.mark.contract
def test_the_contract_says_what_each_voi_ticket_reads():
    section = voice_section()
    for ticket in ("VOI-01", "VOI-02", "VOI-03", "VOI-04", "VOI-05", "VOI-06"):
        assert ticket in section, ticket


@pytest.mark.contract
def test_the_draft_routes_point_to_the_voice_api():
    text = (ROOT / "docs" / "API_CONTRACT.md").read_text(encoding="utf-8")
    draft = text.split("# Balance sheet analysis API (React screen)", 1)[0]
    assert "CTR-04" in draft


@pytest.mark.contract
def test_the_decision_and_the_env_example_are_written():
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    assert "## D29." in decisions
    assert "VOICE_STUB" in (ROOT / ".env.example").read_text(encoding="utf-8")


# --- refused requests are logged too (status, no client value) --------------------------------

CLIENT_MARK = "Zorbaliq"   # in every client value below: body, type, text


def refused_cases():
    return {
        "transcribe-501": ("off", lambda c: transcribe(c, CLIENT_MARK.encode() * 10, f"audio/x-{CLIENT_MARK.lower()}"),
                           501, "voice_transcribe"),
        "speak-501": ("off", lambda c: speak(c, {"text": SPOKEN_SENTENCE}), 501, "voice_speak"),
        "transcribe-413": ("on", lambda c: transcribe(c, make_wav(0.1) + CLIENT_MARK.encode() * (MAX_AUDIO_BYTES // 8)),
                           413, "voice_transcribe"),
        "speak-413": ("on", lambda c: speak(c, {"text": SPOKEN_SENTENCE * (MAX_SPEAK_BYTES // 40)}), 413, "voice_speak"),
        "transcribe-415-type": ("on", lambda c: transcribe(c, make_wav(1), f"audio/x-{CLIENT_MARK.lower()}"),
                                415, "voice_transcribe"),
        "transcribe-415-content": ("on", lambda c: transcribe(c, PDF_BYTES + CLIENT_MARK.encode(), "audio/wav"),
                                   415, "voice_transcribe"),
        "speak-415": ("on", lambda c: speak(c, {"text": SPOKEN_SENTENCE}, f"text/x-{CLIENT_MARK.lower()}"),
                      415, "voice_speak"),
        "transcribe-422": ("on", lambda c: transcribe(c, make_wav(61)), 422, "voice_transcribe"),
    }


@pytest.mark.security
@pytest.mark.parametrize("case", list(refused_cases()))
def test_a_refused_voice_request_is_logged_once_with_its_status_and_no_client_value(monkeypatch, caplog, case):
    stub, send, status, event = refused_cases()[case]
    if stub == "on":
        monkeypatch.setenv("VOICE_STUB", "1")
    else:
        monkeypatch.delenv("VOICE_STUB", raising=False)
    caplog.set_level(logging.DEBUG)
    response = send(voice_client())
    assert response.status_code == status, response.text
    lines = [record.getMessage() for record in caplog.records if record.getMessage().startswith("voice_")]
    assert len(lines) == 1, lines
    assert lines[0].startswith(event + " ")
    assert f"status={status}" in lines[0].split()
    assert f"code={error_code(response)}" in lines[0].split()
    logged = caplog.text + " ".join(repr(record.args) for record in caplog.records)
    assert CLIENT_MARK not in logged and CLIENT_MARK.lower() not in logged
    assert "Phrase témoin" not in logged and "%PDF" not in logged


@pytest.mark.security
def test_a_successful_voice_request_is_logged_once_with_status_200(stub_on, caplog):
    caplog.set_level(logging.DEBUG)
    client = voice_client()
    transcribe(client, make_wav(1))
    speak(client, {"text": "Bonjour."})
    lines = [record.getMessage() for record in caplog.records if record.getMessage().startswith("voice_")]
    assert [line.split()[0] for line in lines] == ["voice_transcribe", "voice_speak"]
    assert all("status=200" in line.split() for line in lines)
