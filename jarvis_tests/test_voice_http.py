"""VOI-01, VOI-03: one call to a Together audio route (backend/voice/together_http.py).

Fake answers in memory: no key, no network. The error messages hold numbers and fixed labels only.
"""

from __future__ import annotations

import logging

import pytest
from providers.errors import (
    ProviderConnectionError,
    ProviderError,
    ProviderHTTPError,
    ProviderStreamError,
    ProviderTimeout,
)
from providers.together_provider import StreamTimeouts, http_transport
from voice.together_http import (
    READ_BYTES,
    RETRY_DELAY_S,
    RETRY_WITHIN_S,
    VOICE_TIMEOUTS,
    TogetherAudio,
)
from voice_fakes import ACCOUNT, FakeAnswer, FakeTransport

URL = "https://api.together.ai/v1/audio/speech"
WITNESS = "Texte témoin du fournisseur à ne jamais montrer"


def audio(*outcomes, **options):
    """A client on a fake transport. Returns ``(client, transport, waits)``."""
    transport, waits = FakeTransport(*outcomes), []
    return TogetherAudio(ACCOUNT, transport=transport, sleep=waits.append, **options), transport, waits


def post(client, body=b"corps", max_bytes=1000):
    return client.post(URL, body, "application/json", "audio/wav", max_bytes)


@pytest.mark.unit
def test_the_body_goes_out_with_the_account_and_the_answer_comes_back_whole():
    answer = FakeAnswer(b"RIFF" + b"\x00" * 200_000, headers={"content-length": "200004"})
    client, transport, waits = audio(answer)
    assert len(post(client, max_bytes=300_000)) == 200_004   # read in several times
    (call,) = transport.calls
    assert (call["url"], call["body"], call["timeouts"]) == (URL, b"corps", VOICE_TIMEOUTS)
    assert call["headers"]["Authorization"] == f"Bearer {ACCOUNT}"
    assert call["headers"]["Content-Type"] == "application/json"
    assert call["headers"]["Accept"] == "audio/wav"
    assert answer.closed and waits == []


@pytest.mark.unit
def test_the_real_transport_is_the_one_of_the_chat_with_shorter_limits():
    assert TogetherAudio(ACCOUNT)._transport is http_transport
    assert (VOICE_TIMEOUTS.connect_s, VOICE_TIMEOUTS.read_s, VOICE_TIMEOUTS.total_s) == (5.0, 30.0, 45.0)


class Clock:
    """Moves forward by the next of ``steps`` each time it is read, then stands still."""

    def __init__(self, *steps):
        self._steps, self._now = list(steps), 0.0

    def __call__(self):
        self._now += self._steps.pop(0) if self._steps else 0.0
        return self._now


@pytest.mark.unit
@pytest.mark.parametrize("status", [400, 401, 402, 403, 404, 413, 429, 504, 524])
def test_a_refusal_is_not_sent_again(status):
    answer = FakeAnswer(WITNESS.encode(), status=status)
    client, transport, _waits = audio(answer)
    with pytest.raises(ProviderHTTPError) as caught:
        post(client)
    assert caught.value.status == status
    assert WITNESS not in str(caught.value)
    assert len(transport.calls) == 1 and answer.closed


@pytest.mark.unit
@pytest.mark.parametrize("failure", [FakeAnswer(status=500), FakeAnswer(status=502), FakeAnswer(status=503),
                                     FakeAnswer(status=529), ProviderConnectionError("dns"),
                                     FakeAnswer(b"RI", headers={"content-length": "10"})],
                         ids=["500", "502", "503", "529", "connection", "cut"])
def test_an_unavailable_service_is_called_once_more(failure):
    client, transport, waits = audio(failure, FakeAnswer(b"RIFF"))
    assert post(client) == b"RIFF"
    assert len(transport.calls) == 2 and waits == [RETRY_DELAY_S]


@pytest.mark.unit
def test_a_service_that_took_long_to_fail_is_not_called_again():
    slow = Clock(0, 0, RETRY_WITHIN_S + 1)   # start of the attempt, of the call, then the failure
    client, transport, _waits = audio(FakeAnswer(status=503), FakeAnswer(b"RIFF"), clock=slow)
    with pytest.raises(ProviderHTTPError):
        post(client)
    assert len(transport.calls) == 1


@pytest.mark.unit
def test_two_failures_are_the_end():
    client, transport, waits = audio(FakeAnswer(status=503))
    with pytest.raises(ProviderHTTPError):
        post(client)
    assert len(transport.calls) == 2 and len(waits) == 1


@pytest.mark.unit
@pytest.mark.parametrize(("failure", "error"), [
    (ProviderTimeout("connect"), ProviderTimeout),
    (FakeAnswer(b"RIFF" * 10, error=TimeoutError(), fail_after=8), ProviderTimeout),
], ids=["connection", "reading"])
def test_a_time_limit_is_not_tried_again(failure, error):
    client, transport, _waits = audio(failure)
    with pytest.raises(error):
        post(client)
    assert len(transport.calls) == 1


@pytest.mark.unit
def test_an_answer_that_is_cut_is_not_given():
    answer = FakeAnswer(b"RIFF" * 10, error=ConnectionResetError(), fail_after=8)
    client, _transport, _waits = audio(answer)
    with pytest.raises(ProviderStreamError):
        post(client)
    assert answer.closed


@pytest.mark.unit
def test_an_answer_that_is_too_heavy_is_refused():
    answer = FakeAnswer(b"x" * 1001)
    client, transport, _waits = audio(answer)
    with pytest.raises(ProviderError):
        post(client, max_bytes=1000)
    assert len(transport.calls) == 1 and answer.closed


@pytest.mark.unit
def test_an_answer_that_never_ends_is_stopped():
    client, _transport, _waits = audio(FakeAnswer(b"x" * 10_000_000), clock=Clock(*[10] * 20),
                                       timeouts=StreamTimeouts(total_s=45.0))
    with pytest.raises(ProviderTimeout):
        post(client, max_bytes=20_000_000)


@pytest.mark.unit
@pytest.mark.parametrize("length", [10, READ_BYTES + 10])
def test_an_answer_that_arrives_late_but_whole_is_kept(length):
    client, _transport, _waits = audio(FakeAnswer(b"x" * length), clock=Clock(0, 0, *([1] if length > READ_BYTES else []), 60))
    assert len(post(client, max_bytes=2 * READ_BYTES)) == length


@pytest.mark.security
@pytest.mark.parametrize("missing", [None, "", "   "])
def test_without_the_account_the_client_is_not_built(missing):
    with pytest.raises(ValueError, match="TOGETHER_API_KEY"):
        TogetherAudio(missing)


@pytest.mark.security
@pytest.mark.parametrize("pasted", [f"«{ACCOUNT}»", f"{ACCOUNT}\nX-Autre: 1", f"{ACCOUNT} {ACCOUNT}", f"{ACCOUNT}\x00"])
def test_an_account_badly_pasted_is_refused_without_being_shown(pasted):
    with pytest.raises(ValueError, match="TOGETHER_API_KEY") as caught:
        TogetherAudio(pasted)
    assert ACCOUNT not in str(caught.value)


@pytest.mark.security
def test_neither_the_account_nor_the_provider_text_is_shown_or_logged(caplog):
    caplog.set_level(logging.DEBUG)
    client, _transport, _waits = audio(FakeAnswer(WITNESS.encode(), status=503))
    with pytest.raises(ProviderHTTPError):
        post(client, body=b"Phrase dite par l'utilisateur")
    logged = caplog.text + repr(client) + repr(vars(client).get("_timeouts"))
    assert "voice_retry" in logged
    for private in (ACCOUNT, WITNESS, "Phrase dite"):
        assert private not in logged
