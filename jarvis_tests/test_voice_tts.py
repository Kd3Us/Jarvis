"""VOI-03: real French speech (backend/voice/tts.py, backend/voice/wav.py) behind ``POST /api/voice/speak``.

Fake Together answers in memory: no key, no network, no cost. The request follows the public reference of the
route (JSON: model, input, voice, language, response_format), read on 2026-12-28.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import struct
import tempfile
import threading
import time
import wave

import pytest
from api import create_app
from fastapi.testclient import TestClient
from providers.errors import (
    ProviderConnectionError,
    ProviderError,
    ProviderHTTPError,
    ProviderTimeout,
)
from test_api import BASE_URL, ECHO, error_code, no_real_client  # noqa: F401 - autouse fixture: no .env
from voice.contract import Speech
from voice.together_http import TogetherAudio
from voice.tts import (
    GROUP_CHARS,
    PARALLEL_CALLS,
    PAUSE_S,
    FallbackSpeaker,
    TogetherSpeaker,
    groups_of,
)
from voice.wav import build_wav, read_wav
from voice_fakes import ACCOUNT, FakeAnswer, FakeTransport

MODEL, VOICE = "hexgrad/Kokoro-82M", "ff_siwis"
RATE = 24_000
ROUTE = "/api/voice/speak"
ANSWER = "## Ce qui va mal\n- La **marge brute** est de 20,00 % 😟\n- Le CA est de 7 200 000 €"
SAID = ["Ce qui va mal.", "La marge brute est de vingt pour cent.",
        "Le chiffre d'affaires est de sept millions deux cent mille euros."]


def wav(frames: int, rate: int = RATE, channels: int = 1, sample: int = 100) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(struct.pack("<h", sample) * frames * channels)
    return buffer.getvalue()


def speaker(*outcomes, transport=None):
    transport = transport or FakeTransport(*(outcomes or (FakeAnswer(wav(2400)),)))
    client = TogetherAudio(ACCOUNT, transport=transport, sleep=lambda _seconds: None)
    return TogetherSpeaker(client, MODEL, VOICE), transport


def sent(transport) -> list[dict]:
    return [json.loads(call["body"].decode("utf-8")) for call in transport.calls]


# --- the WAV --------------------------------------------------------------------------------------


@pytest.mark.unit
def test_a_wav_is_read_and_built_again():
    sound = read_wav(wav(2400))
    assert (sound.rate, len(sound.frames)) == (RATE, 4800)
    assert read_wav(build_wav(sound.rate, sound.frames)) == sound
    with wave.open(io.BytesIO(build_wav(RATE, sound.frames))) as reader:
        assert (reader.getnchannels(), reader.getsampwidth(), reader.getnframes()) == (1, 2, 2400)


@pytest.mark.unit
@pytest.mark.parametrize("announced", [0, 0xFFFFFFFF, 0x7FFFFFFF])
def test_a_size_that_was_not_known_when_the_header_was_written_does_not_lose_the_sound(announced):
    data = bytearray(wav(2400))
    data[4:8] = struct.pack("<I", announced)
    position = data.index(b"data") + 4
    data[position:position + 4] = struct.pack("<I", announced)
    assert len(read_wav(bytes(data)).frames) == 4800


@pytest.mark.unit
def test_what_follows_the_sound_is_not_played():
    assert len(read_wav(wav(2400) + b"LIST\x04\x00\x00\x00abcd").frames) == 4800


@pytest.mark.unit
@pytest.mark.parametrize("rate", [0, 1, 7999, 192_001, 2**31, 2**32 - 1])
def test_an_impossible_rate_is_refused(rate):
    data = bytearray(wav(10))
    position = data.index(b"fmt ") + 12
    data[position:position + 4] = struct.pack("<I", rate)
    with pytest.raises(ProviderError):
        read_wav(bytes(data))


@pytest.mark.unit
@pytest.mark.parametrize("data", [b"", b"ID3" + b"\x00" * 100, b"RIFF\x00\x00\x00\x00WAVE", wav(10)[:30], wav(10, channels=2),
                                  wav(0), wav(10).replace(b"\x01\x00\x01\x00", b"\x03\x00\x01\x00", 1)],
                         ids=["empty", "mp3", "no chunk", "cut", "stereo", "no sound", "float"])
def test_another_format_is_refused(data):
    with pytest.raises(ProviderError):
        read_wav(data)


# --- groups of sentences -----------------------------------------------------------------------------


@pytest.mark.unit
def test_short_sentences_are_said_together_and_nothing_is_lost():
    sentences = [f"Phrase numéro {i}." for i in range(100)]
    groups = groups_of(sentences)
    assert [sentence for group in groups for sentence in group] == sentences
    assert 1 < len(groups) < 20
    assert all(sum(len(sentence) + 1 for sentence in group) <= GROUP_CHARS + 1 for group in groups)


@pytest.mark.unit
def test_a_long_sentence_is_alone():
    long = "a" * (GROUP_CHARS + 1)
    assert groups_of(["Un.", long, "Deux."]) == [["Un."], [long], ["Deux."]]


# --- one provider ------------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_voice_gets_clean_french_never_the_markdown():
    provider, transport = speaker()
    provider.speak(ANSWER, VOICE, "wav")
    assert [call["url"] for call in transport.calls] == ["https://api.together.ai/v1/audio/speech"]
    assert sent(transport) == [{"model": MODEL, "voice": VOICE, "input": " ".join(SAID), "language": "fr",
                                "response_format": "wav", "stream": False}]


@pytest.mark.unit
def test_the_sound_has_one_timing_per_sentence_inside_its_length():
    provider, _transport = speaker(FakeAnswer(wav(RATE * 6)))
    speech = provider.speak(ANSWER, VOICE, "wav")
    assert (speech.format, speech.voice, speech.duration_ms) == ("wav", VOICE, 6000)
    assert [timing.text for timing in speech.timings] == SAID
    limits = [0, *(timing.end_ms for timing in speech.timings)]
    assert [timing.start_ms for timing in speech.timings] == limits[:-1]
    assert limits[-1] == 6000 and limits == sorted(limits)


class SlowFirstTransport:
    """Answers each group with a sound whose length tells its place; the first group answers last."""

    def __init__(self, groups):
        self._places = {" ".join(group): place for place, group in enumerate(groups, start=1)}
        self._others_done = threading.Event()
        self.calls: list[dict] = []

    def __call__(self, url, body, headers, timeouts):
        self.calls.append({"url": url, "body": body, "headers": headers})
        place = self._places[json.loads(body)["input"]]
        if place == 1:
            self._others_done.wait(timeout=5)
        else:
            self._others_done.set()
        return FakeAnswer(wav(RATE * place // 10, sample=place))


@pytest.mark.unit
def test_the_groups_are_put_back_in_order_with_exact_limits():
    text = "\n".join(f"La phrase numéro {i} explique la situation de l'entreprise en quelques mots" for i in range(12))
    from voice.speech_text import spoken_sentences

    groups = groups_of(spoken_sentences(text))
    assert len(groups) >= 3
    transport = SlowFirstTransport(groups)
    provider, _transport = speaker(transport=transport)
    speech = provider.speak(text, VOICE, "wav")
    frames = read_wav(speech.audio).frames
    expected = b"".join(struct.pack("<h", place) * (RATE * place // 10) for place in range(1, len(groups) + 1))
    assert frames == expected
    first_of_second_group = speech.timings[len(groups[0])]
    assert first_of_second_group.start_ms == 100   # the first group lasts 0.1 s
    assert speech.timings[-1].end_ms == speech.duration_ms == sum(100 * p for p in range(1, len(groups) + 1))
    assert len(transport.calls) == len(groups)


@pytest.mark.unit
def test_one_missing_part_is_a_failure_never_a_speech_with_a_hole():
    provider, _transport = speaker(FakeAnswer(wav(100)), FakeAnswer(status=400))
    with pytest.raises(ProviderHTTPError):
        provider.speak("Une phrase assez longue pour remplir un groupe entier de mots.\n" * 12, VOICE, "wav")


LONG_TEXT = "\n".join(f"La phrase numéro {i} explique la situation de l'entreprise en quelques mots" for i in range(60))


class GaugeTransport:
    """Counts the calls that run at the same time. ``failing``: the place of the call refused at once."""

    def __init__(self, failing: int = 0):
        self.failing = failing
        self.release = threading.Event()
        self.lock = threading.Lock()
        self.running = self.most = self.started = 0

    def __call__(self, url, body, headers, timeouts):
        with self.lock:
            self.started += 1
            place = self.started
            self.running += 1
            self.most = max(self.most, self.running)
        try:
            if place == self.failing:
                raise ProviderHTTPError(400)
            self.release.wait(timeout=5 if self.failing else 0.02)
            return FakeAnswer(wav(100))
        finally:
            with self.lock:
                self.running -= 1


@pytest.mark.unit
def test_a_few_calls_run_at_the_same_time_never_more():
    transport = GaugeTransport()
    speaker(transport=transport)[0].speak(LONG_TEXT, VOICE, "wav")
    assert 1 < transport.most <= PARALLEL_CALLS < transport.started


@pytest.mark.unit
def test_a_failure_is_known_at_once_and_the_waiting_groups_are_not_called():
    transport = GaugeTransport(failing=2)   # the first group would answer 5 seconds later
    started = time.perf_counter()
    try:
        with pytest.raises(ProviderHTTPError):
            speaker(transport=transport)[0].speak(LONG_TEXT, VOICE, "wav")
        assert time.perf_counter() - started < 2
    finally:
        transport.release.set()
    assert transport.started <= PARALLEL_CALLS + 1


@pytest.mark.unit
def test_two_rates_cannot_be_joined():
    provider, _transport = speaker(FakeAnswer(wav(100)), FakeAnswer(wav(100, rate=16_000)))
    with pytest.raises(ProviderError):
        provider.speak("Une phrase assez longue pour remplir un groupe entier de mots.\n" * 12, VOICE, "wav")


@pytest.mark.unit
def test_an_answer_that_is_not_a_sound_is_an_error():
    provider, _transport = speaker(FakeAnswer(b'{"error": {"message": "x"}}'))
    with pytest.raises(ProviderError):
        provider.speak("Bonjour.", VOICE, "wav")


# --- health and order of the providers -------------------------------------------------------------------


class FakeSpeaker:
    def __init__(self, name, error=None):
        self.name, self.error, self.calls = name, error, []

    def health(self):
        return True

    def speak(self, text, voice, format):
        self.calls.append(voice)
        if self.error is not None:
            raise self.error
        return Speech(audio=self.name.encode(), format=format, voice=self.name, duration_ms=1, timings=())


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


@pytest.mark.unit
def test_the_first_provider_speaks_alone_when_it_works():
    first, second = FakeSpeaker("un"), FakeSpeaker("deux")
    assert FallbackSpeaker([first, second]).speak("Bonjour.", VOICE, "wav").voice == "un"
    assert (first.calls, second.calls) == ([VOICE], [])


@pytest.mark.unit
@pytest.mark.parametrize("error", [ProviderConnectionError("dns"), ProviderTimeout("total"), ProviderHTTPError(503),
                                   ProviderHTTPError(403), ProviderHTTPError(404), ProviderError("format inattendu")])
def test_the_second_provider_takes_over(error):
    first, second = FakeSpeaker("un", error), FakeSpeaker("deux")
    assert FallbackSpeaker([first, second]).speak("Bonjour.", VOICE, "wav").voice == "deux"


@pytest.mark.unit
@pytest.mark.parametrize("status", [401, 402, 429])
def test_the_second_one_is_not_called_when_the_account_is_refused(status):
    """Both are on the same account: the answer would be the same, after another wait (D18 for 429)."""
    second = FakeSpeaker("deux")
    with pytest.raises(ProviderHTTPError):
        FallbackSpeaker([FakeSpeaker("un", ProviderHTTPError(status)), second]).speak("Bonjour.", VOICE, "wav")
    assert second.calls == []


@pytest.mark.unit
def test_when_all_fail_the_error_is_the_one_of_the_first():
    chain = FallbackSpeaker([FakeSpeaker("un", ProviderHTTPError(404)), FakeSpeaker("deux", ProviderTimeout("total"))])
    with pytest.raises(ProviderHTTPError) as caught:
        chain.speak("Bonjour.", VOICE, "wav")
    assert caught.value.status == 404


@pytest.mark.unit
def test_a_provider_that_failed_is_tried_last_for_a_while():
    clock = Clock()
    first, second = FakeSpeaker("un", ProviderTimeout("total")), FakeSpeaker("deux")
    chain = FallbackSpeaker([first, second], clock=clock)
    chain.speak("Bonjour.", VOICE, "wav")
    chain.speak("Bonjour.", VOICE, "wav")
    assert (len(first.calls), len(second.calls)) == (1, 2)   # no second wait for the time limit
    clock.now = PAUSE_S + 1
    first.error = None
    assert chain.speak("Bonjour.", VOICE, "wav").voice == "un"


@pytest.mark.unit
def test_the_only_provider_is_always_tried():
    first = FakeSpeaker("un", ProviderTimeout("total"))
    chain = FallbackSpeaker([first], clock=Clock())
    for _attempt in range(2):
        with pytest.raises(ProviderTimeout):
            chain.speak("Bonjour.", VOICE, "wav")
    assert len(first.calls) == 2
    assert chain.health() is False
    first.error = None
    assert chain.speak("Bonjour.", VOICE, "wav").voice == "un"
    assert chain.health() is True


@pytest.mark.unit
def test_a_mistake_of_the_code_is_not_hidden_by_the_fallback():
    second = FakeSpeaker("deux")
    with pytest.raises(KeyError):
        FallbackSpeaker([FakeSpeaker("un", KeyError("x")), second]).speak("Bonjour.", VOICE, "wav")
    assert second.calls == []


# --- the route ---------------------------------------------------------------------------------------


def send(client: TestClient, text="Bonjour.", **more):
    return client.post(ROUTE, json={"text": text, **more}, headers=ECHO)


def client_with(*outcomes) -> TestClient:
    provider, _transport = speaker(*outcomes)
    return TestClient(create_app(llm_factory=lambda: None, voice_provider_factory=lambda: provider), base_url=BASE_URL)


@pytest.fixture(autouse=True)
def stub_off(monkeypatch):
    monkeypatch.delenv("VOICE_STUB", raising=False)
    monkeypatch.setattr("voice.tts._PAUSED_UNTIL", {})


@pytest.mark.contract
def test_the_route_answers_a_real_sound():
    body = send(client_with(FakeAnswer(wav(RATE))), ANSWER).json()
    assert (body["stub"], body["format"], body["mime_type"], body["voice"], body["duration_ms"]) == (
        False, "wav", "audio/wav", VOICE, 1000)
    assert read_wav(base64.b64decode(body["audio"], validate=True)).rate == RATE
    assert [timing["text"] for timing in body["timings"]] == SAID


@pytest.mark.contract
@pytest.mark.parametrize("text", ["***", "🎉🎉", "---", "| | |"])
def test_a_text_without_any_word_is_refused_before_any_call(text):
    provider, transport = speaker()
    app = create_app(llm_factory=lambda: None, voice_provider_factory=lambda: provider)
    response = send(TestClient(app, base_url=BASE_URL), text)
    assert (response.status_code, error_code(response)) == (400, "invalid_request")
    assert transport.calls == []


@pytest.mark.contract
@pytest.mark.parametrize(("answer", "status", "code"), [
    (FakeAnswer(status=400), 502, "provider_error"), (FakeAnswer(status=401), 502, "provider_error"),
    (FakeAnswer(status=402), 502, "provider_error"), (FakeAnswer(status=404), 502, "provider_error"),
    (FakeAnswer(status=429), 429, "rate_limited"), (FakeAnswer(status=503), 503, "provider_unavailable"),
    (FakeAnswer(status=504), 504, "timeout"), (FakeAnswer(b"ID3"), 502, "provider_error"),
], ids=["400", "401", "402", "404", "429", "503", "504", "not a wav"])
def test_each_failure_of_the_provider_has_a_clear_message(answer, status, code):
    response = send(client_with(answer))
    assert (response.status_code, error_code(response)) == (status, code)
    assert response.json()["error"]["message"]


# --- the application -----------------------------------------------------------------------------------


@pytest.fixture
def real_app(monkeypatch):
    """The application with its real factories; only the transport is fake."""
    transport = FakeTransport(FakeAnswer(wav(100)))
    monkeypatch.setattr("voice.together_http.http_transport", transport)
    monkeypatch.setenv("TOGETHER_API_KEY", ACCOUNT)
    for name in ("TTS_MODEL", "TTS_VOICE", "TTS_FALLBACK_MODEL", "TTS_FALLBACK_VOICE"):
        monkeypatch.delenv(name, raising=False)
    return TestClient(create_app(), base_url=BASE_URL), transport


@pytest.mark.integration
def test_the_application_uses_the_model_and_the_voice_of_the_settings(real_app, monkeypatch):
    client, transport = real_app
    assert send(client).status_code == 200
    monkeypatch.setenv("TTS_MODEL", "un/autre-modele")
    monkeypatch.setenv("TTS_VOICE", "ff_autre")
    transport.calls.clear()
    assert send(client).json()["voice"] == "ff_autre"
    assert [(body["model"], body["voice"]) for body in sent(transport)] == [("un/autre-modele", "ff_autre")]


@pytest.mark.integration
def test_a_fallback_is_used_only_when_the_settings_give_its_model_and_its_voice(monkeypatch):
    def answers(url, body, headers, timeouts):
        asked.append((json.loads(body)["model"], json.loads(body)["voice"]))
        return FakeAnswer(wav(100)) if asked[-1][0] == "repli/modele" else FakeAnswer(status=404)

    asked: list[tuple[str, str]] = []
    monkeypatch.setattr("voice.together_http.http_transport", answers)
    monkeypatch.setenv("TOGETHER_API_KEY", ACCOUNT)
    monkeypatch.delenv("TTS_FALLBACK_VOICE", raising=False)
    monkeypatch.setenv("TTS_FALLBACK_MODEL", "repli/modele")
    client = TestClient(create_app(), base_url=BASE_URL)
    assert send(client).status_code == 502          # a model without its voice is not used
    monkeypatch.setenv("TTS_FALLBACK_VOICE", "voix_repli")
    monkeypatch.setattr("voice.tts._PAUSED_UNTIL", {})
    asked.clear()
    response = send(client)
    assert response.status_code == 200 and response.json()["voice"] == "voix_repli"
    assert asked == [(MODEL, VOICE), ("repli/modele", "voix_repli")]
    asked.clear()
    assert send(client).status_code == 200          # remembered from one request to the next
    assert asked == [("repli/modele", "voix_repli")]


@pytest.mark.contract
def test_without_the_account_the_message_says_what_to_add(real_app, monkeypatch):
    client, transport = real_app
    monkeypatch.delenv("TOGETHER_API_KEY")
    response = send(client)
    assert (response.status_code, error_code(response)) == (503, "setup_error")
    assert "TOGETHER_API_KEY" in response.json()["error"]["message"]
    assert transport.calls == []


@pytest.mark.contract
@pytest.mark.parametrize(("status", "variable"), [(401, "TOGETHER_API_KEY"), (404, "TTS_MODEL")])
def test_the_message_names_the_variable_of_the_voice_whatever_the_text_provider_is(status, variable, real_app, monkeypatch):
    """The voice is always on Together: with Groq for the text, a message on GROQ_KEY or LLM_MODEL would mislead."""
    client, _transport = real_app
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setattr("voice.together_http.http_transport", FakeTransport(FakeAnswer(status=status)))
    message = send(client).json()["error"]["message"]
    assert variable in message and "GROQ" not in message and "LLM_MODEL" not in message


@pytest.mark.contract
def test_an_injected_provider_wins_over_the_real_one(monkeypatch):
    monkeypatch.setenv("TOGETHER_API_KEY", ACCOUNT)
    real = FakeTransport(FakeAnswer(wav(100)))
    monkeypatch.setattr("voice.together_http.http_transport", real)
    injected = FakeSpeaker("injecté")
    client = TestClient(create_app(voice_provider_factory=lambda: injected), base_url=BASE_URL)
    assert send(client).json()["voice"] == "injecté"
    assert real.calls == []


@pytest.mark.contract
def test_the_stub_still_wins(real_app, monkeypatch):
    client, transport = real_app
    monkeypatch.setenv("VOICE_STUB", "1")
    assert send(client).json()["stub"] is True
    assert transport.calls == []


# --- privacy ---------------------------------------------------------------------------------------------


@pytest.mark.security
@pytest.mark.parametrize("answer", [FakeAnswer(wav(100)), FakeAnswer(b"Sorvenac", status=500)], ids=["said", "failure"])
def test_nothing_that_is_said_is_logged_or_written(answer, caplog, monkeypatch, tmp_path):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    caplog.set_level(logging.DEBUG)
    send(client_with(answer), "La marge de Sorvenac baisse.")
    logged = caplog.text + " ".join(repr(record.args) for record in caplog.records)
    assert "voice_speak" in logged
    assert "Sorvenac" not in logged and ACCOUNT not in logged
    assert list(tmp_path.iterdir()) == []
