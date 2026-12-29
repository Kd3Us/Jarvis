"""VOI-01: real French transcription (backend/voice/stt.py) behind ``POST /api/voice/transcribe``.

Fake Together answers in memory: no key, no network, no cost. The request follows the public reference of
the route (multipart: file, model, language, response_format), read on 2026-12-28.
"""

from __future__ import annotations

import json
import logging
import tempfile
from email.parser import BytesParser
from email.policy import HTTP

import pytest
from api import create_app
from fastapi.testclient import TestClient
from providers.errors import ProviderError
from test_api import BASE_URL, ECHO, error_code, no_real_client  # noqa: F401 - autouse fixture: no .env
from test_api_voice import MP4_BYTES, OGG_BYTES, WEBM_BYTES, make_wav
from voice import stt
from voice.together_http import TogetherAudio
from voice_fakes import ACCOUNT, FakeAnswer, FakeTransport

MODEL = "openai/whisper-large-v3"
HEARD = "Quel est le chiffre d'affaires de Sorvenac ?"
ROUTE = "/api/voice/transcribe"


def heard(text=HEARD, duration=3.2, **more) -> FakeAnswer:
    body = {"task": "transcribe", "language": "french", "duration": duration, "text": text, "segments": [], **more}
    return FakeAnswer(json.dumps(body).encode("utf-8"))


def transcriber(*outcomes):
    transport = FakeTransport(*outcomes)
    client = TogetherAudio(ACCOUNT, transport=transport, sleep=lambda _seconds: None)
    return stt.TogetherTranscriber(client, MODEL), transport


def sent_parts(call: dict) -> dict:
    """The multipart body as the provider reads it: ``{name: (file name, type, content)}``."""
    head = f"Content-Type: {call['headers']['Content-Type']}\r\n\r\n".encode()
    message = BytesParser(policy=HTTP).parsebytes(head + call["body"])
    return {part.get_param("name", header="content-disposition"):
            (part.get_filename(), part.get_content_type(), part.get_payload(decode=True))
            for part in message.iter_parts()}


# --- the request ------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("mime_type", "audio", "file_name"), [
    ("audio/webm", WEBM_BYTES, "dictee.webm"), ("audio/wav", make_wav(1), "dictee.wav"),
    ("audio/ogg", OGG_BYTES, "dictee.ogg"), ("audio/mp4", MP4_BYTES, "dictee.m4a"),
])
def test_the_audio_goes_out_unchanged_with_the_model_and_french(mime_type, audio, file_name):
    provider, transport = transcriber(heard())
    provider.transcribe(audio, mime_type, "fr")
    (call,) = transport.calls
    assert call["url"] == "https://api.together.ai/v1/audio/transcriptions"
    parts = sent_parts(call)
    assert {name: content for name, (_file, _type, content) in parts.items() if name != "file"} == {
        "model": MODEL.encode(), "language": b"fr", "response_format": b"verbose_json"}
    assert parts["file"] == (file_name, mime_type, audio)


@pytest.mark.unit
def test_the_body_is_written_as_the_standard_says(monkeypatch):
    """Byte by byte once: some servers refuse a body whose lines do not end with CR LF."""
    monkeypatch.setattr(stt.secrets, "token_hex", lambda _size: "s")
    body, content_type = stt.multipart_body({"model": "m", "language": "fr"}, "dictee.webm", "audio/webm", b"\x00\n")
    assert content_type == "multipart/form-data; boundary=echo-s"
    assert body == (b'--echo-s\r\nContent-Disposition: form-data; name="model"\r\n\r\nm\r\n'
                    b'--echo-s\r\nContent-Disposition: form-data; name="language"\r\n\r\nfr\r\n'
                    b'--echo-s\r\nContent-Disposition: form-data; name="file"; filename="dictee.webm"\r\n'
                    b"Content-Type: audio/webm\r\n\r\n\x00\n\r\n--echo-s--\r\n")


@pytest.mark.unit
def test_the_separator_is_never_in_the_audio(monkeypatch):
    drawn = iter(["pris", "libre"])
    monkeypatch.setattr(stt.secrets, "token_hex", lambda _size: next(drawn))
    audio = WEBM_BYTES + b"\r\n--echo-pris\r\n--\r\n\r\n" + bytes(range(256))
    provider, transport = transcriber(heard())
    provider.transcribe(audio, "audio/webm", "fr")
    assert transport.calls[0]["headers"]["Content-Type"].endswith("=echo-libre")
    assert sent_parts(transport.calls[0])["file"][2] == audio


# --- the answer -------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_answer_gives_the_text_the_language_and_the_duration():
    provider, _transport = transcriber(heard("  " + HEARD + "\n"))
    result = provider.transcribe(WEBM_BYTES, "audio/webm", "fr")
    assert (result.text, result.language, result.duration_ms) == (HEARD, "fr", 3200)


@pytest.mark.unit
def test_the_text_is_one_line_the_chat_accepts():
    from agents.chat import check_question

    provider, _transport = transcriber(heard("Combien\u0000 de jours\r\n de\tcréances ?\u0007"))
    text = provider.transcribe(WEBM_BYTES, "audio/webm", "fr").text
    assert text == "Combien de jours de créances ?"
    assert check_question(text) == text


@pytest.mark.unit
def test_silence_gives_an_empty_text_not_an_error():
    provider, _transport = transcriber(heard("  "))
    assert provider.transcribe(WEBM_BYTES, "audio/webm", "fr").text == ""


@pytest.mark.unit
@pytest.mark.parametrize("duration", [None, "3.2", True, -1, float("nan"), float("inf")])
def test_a_duration_that_is_not_a_number_is_unknown(duration):
    provider, _transport = transcriber(heard(duration=duration))
    assert provider.transcribe(WEBM_BYTES, "audio/webm", "fr").duration_ms is None


@pytest.mark.unit
@pytest.mark.parametrize("body", [b"", b"<html>", b"[]", b'"texte"', b'{"language": "fr"}', b'{"text": null}',
                                  b'{"text": 12}', b"\xff\xfe"])
def test_an_unreadable_answer_is_an_error_never_an_empty_text(body):
    provider, _transport = transcriber(FakeAnswer(body))
    with pytest.raises(ProviderError) as caught:
        provider.transcribe(WEBM_BYTES, "audio/webm", "fr")
    assert caught.value.__suppress_context__ or caught.value.__context__ is None   # no provider text in a traceback
    assert "html" not in str(caught.value) and "texte" not in str(caught.value).replace("sans texte", "")


# --- the route --------------------------------------------------------------------------------


def client_with(*outcomes) -> TestClient:
    provider, _transport = transcriber(*outcomes)
    app = create_app(llm_factory=lambda: None, voice_provider_factory=lambda: provider)
    return TestClient(app, base_url=BASE_URL)


def send(client: TestClient, audio=WEBM_BYTES, content_type="audio/webm;codecs=opus"):
    return client.post(ROUTE, content=audio, headers={**ECHO, "Content-Type": content_type})


@pytest.fixture(autouse=True)
def stub_off(monkeypatch):
    monkeypatch.delenv("VOICE_STUB", raising=False)


@pytest.mark.contract
def test_the_route_answers_the_real_transcription():
    response = send(client_with(heard()))
    assert response.status_code == 200, response.text
    assert response.json() == {"text": HEARD, "language": "fr", "duration_ms": 3200, "stub": False}


@pytest.mark.contract
@pytest.mark.parametrize(("duration", "status"), [(60.0, 200), (60.12, 200), (61.1, 422), (3600.0, 422)])
def test_the_duration_given_by_the_provider_is_checked(duration, status):
    """A WebM has no length the code can read before the call: its limit is checked after it. A browser stopped
    at 60 s records a little more, hence the margin of one second."""
    response = send(client_with(heard(duration=duration)))
    assert response.status_code == status
    if status == 422:
        assert error_code(response) == "audio_too_long"
        assert HEARD not in response.text


@pytest.mark.contract
@pytest.mark.parametrize(("duration", "status"), [(60.02, 200), (600.0, 422)])
def test_a_wav_is_checked_again_with_the_duration_of_the_provider(duration, status):
    """A compressed sound in a WAV looks much shorter than it is when only its bytes are counted."""
    response = send(client_with(heard(duration=duration)), make_wav(60), "audio/wav")
    assert response.status_code == status, response.text


@pytest.mark.contract
def test_an_answer_without_duration_is_accepted():
    response = send(client_with(heard(duration=None)))
    assert (response.status_code, response.json()["duration_ms"]) == (200, None)


@pytest.mark.contract
@pytest.mark.parametrize(("answer", "status", "code"), [
    (FakeAnswer(status=400), 502, "provider_error"), (FakeAnswer(status=401), 502, "provider_error"),
    (FakeAnswer(status=402), 502, "provider_error"), (FakeAnswer(status=413), 502, "provider_error"),
    (FakeAnswer(status=429), 429, "rate_limited"), (FakeAnswer(status=503), 503, "provider_unavailable"),
    (FakeAnswer(status=504), 504, "timeout"), (FakeAnswer(b"pas du JSON"), 502, "provider_error"),
], ids=["400", "401", "402", "413", "429", "503", "504", "unreadable"])
def test_each_failure_of_the_provider_has_a_clear_message(answer, status, code):
    response = send(client_with(answer))
    assert (response.status_code, error_code(response)) == (status, code)
    message = response.json()["error"]["message"]
    assert message and "JSON" not in message and str(answer.status) not in message


@pytest.mark.contract
@pytest.mark.parametrize(("status", "variable"), [(401, "TOGETHER_API_KEY"), (404, "STT_MODEL")])
def test_the_message_names_the_variable_of_the_voice_not_the_one_of_the_text_model(status, variable, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    message = send(client_with(FakeAnswer(status=status))).json()["error"]["message"]
    assert variable in message
    assert "GROQ" not in message.upper() and "LLM_MODEL" not in message


# --- the application ----------------------------------------------------------------------------


@pytest.fixture
def real_app(monkeypatch):
    """The application with its real factories; only the transport is fake."""
    transport = FakeTransport(heard())
    monkeypatch.setattr("voice.together_http.http_transport", transport)
    monkeypatch.setenv("TOGETHER_API_KEY", ACCOUNT)
    return TestClient(create_app(), base_url=BASE_URL), transport


@pytest.mark.integration
def test_the_application_uses_the_model_of_the_dictation_role(real_app, monkeypatch):
    client, transport = real_app
    assert send(client).json()["text"] == HEARD
    assert sent_parts(transport.calls[0])["model"][2] == MODEL.encode()
    monkeypatch.setenv("STT_MODEL", "un/autre-modele")
    send(client)
    assert sent_parts(transport.calls[1])["model"][2] == b"un/autre-modele"


@pytest.mark.integration
def test_the_dictation_does_not_depend_on_the_text_provider(real_app, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")   # Groq writes the analysis, Together hears
    client, _transport = real_app
    assert send(client).status_code == 200


@pytest.mark.contract
def test_without_the_account_the_message_says_what_to_add(real_app, monkeypatch):
    client, transport = real_app
    monkeypatch.delenv("TOGETHER_API_KEY")
    response = send(client)
    assert (response.status_code, error_code(response)) == (503, "setup_error")
    assert "TOGETHER_API_KEY" in response.json()["error"]["message"]
    assert transport.calls == []


@pytest.mark.contract
def test_an_injected_provider_wins_over_the_real_one(real_app):
    _client, transport = real_app
    provider, injected = transcriber(heard("Fournisseur injecté."))
    client = TestClient(create_app(voice_provider_factory=lambda: provider), base_url=BASE_URL)
    assert send(client).json()["text"] == "Fournisseur injecté."
    assert (len(injected.calls), transport.calls) == (1, [])


@pytest.mark.contract
def test_the_stub_still_wins(real_app, monkeypatch):
    client, transport = real_app
    monkeypatch.setenv("VOICE_STUB", "1")
    assert send(client).json()["stub"] is True
    assert transport.calls == []


# --- privacy ------------------------------------------------------------------------------------


@pytest.mark.security
@pytest.mark.parametrize("answer", [heard(), FakeAnswer(HEARD.encode(), status=500)], ids=["heard", "failure"])
def test_nothing_that_was_said_is_logged_or_written(answer, caplog, monkeypatch, tmp_path):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    caplog.set_level(logging.DEBUG)
    send(client_with(answer))
    logged = caplog.text + " ".join(repr(record.args) for record in caplog.records)
    assert "voice_transcribe" in logged
    assert "Sorvenac" not in logged and ACCOUNT not in logged
    assert list(tmp_path.iterdir()) == []


@pytest.mark.contract
def test_the_status_of_the_provider_is_logged_to_find_the_cause(caplog):
    caplog.set_level(logging.WARNING)
    send(client_with(FakeAnswer(status=400)))
    assert "voice_failed error=ProviderHTTPError status=400 code=provider_error" in caplog.text
