"""QUA-03: the calls to a provider are spread out, and a 429 makes everybody wait (providers/rate_limiter.py).

A token bucket: a burst at once, then a steady rate. After a 429, a pause shared by every thread of the process. The
clock and the wait are fake, except in the test with threads. Written before the implementation (D13).
"""

import logging
import threading
import time

import config
import httpx
import pytest
from providers import factory, groq_provider, rate_limiter
from providers.errors import ProviderConnectionError, ProviderHTTPError
from providers.rate_limiter import (
    MAX_PAUSE_S,
    MAX_WAIT_S,
    RateLimiter,
    limited,
    limiter_for,
)
from providers.together_provider import StreamTimeouts, TogetherLLMProvider
from test_together_provider import USER, FakeStream, FakeTransport, finish, sse
from test_together_provider import text as piece

LOGGER = "providers.rate_limiter"


class Clock:
    """A clock that only moves when somebody waits."""

    def __init__(self):
        self.now = 1000.0
        self.waits = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.waits.append(round(seconds, 6))
        self.now += seconds


@pytest.fixture
def clock():
    return Clock()


def bucket(clock, per_minute=60, burst=10):
    return RateLimiter("test", per_minute, burst, clock=clock, sleep=clock.sleep)


# --- the bucket ------------------------------------------------------------------------------------------


@pytest.mark.unit
def test_a_burst_leaves_at_once_then_one_request_a_second(clock):
    limiter = bucket(clock)
    for _ in range(10):
        limiter.acquire()
    assert clock.waits == []
    for _ in range(3):
        limiter.acquire()
    assert clock.waits == [1.0, 1.0, 1.0]


@pytest.mark.unit
def test_the_bucket_fills_up_again_with_time_but_never_over_the_burst(clock):
    limiter = bucket(clock, burst=2)
    limiter.acquire()
    limiter.acquire()
    clock.now += 3600
    for _ in range(2):
        limiter.acquire()
    assert clock.waits == []
    limiter.acquire()
    assert clock.waits == [1.0]


@pytest.mark.unit
def test_a_usual_analysis_never_waits(clock):
    """D36: 18 calls in 42 s."""
    limiter = bucket(clock)
    for _ in range(18):
        limiter.acquire()
        limiter.accepted()
        clock.now += 42 / 18
    assert clock.waits == []


# --- after a 429 --------------------------------------------------------------------------------------------


@pytest.mark.unit
def test_everybody_waits_for_the_time_told_by_the_provider(clock):
    limiter = bucket(clock)
    limiter.refused(7)
    limiter.acquire()
    assert sum(clock.waits) == 7


@pytest.mark.unit
def test_without_a_time_the_pause_doubles_then_starts_again_after_an_answer(clock):
    limiter = bucket(clock)
    pauses = []
    for _ in range(7):
        before = clock.now
        limiter.refused()
        limiter.acquire()
        pauses.append(round(clock.now - before, 6))
    assert pauses == [1, 2, 4, 8, 8, 8, 8]                 # as the retries of the two providers
    limiter.accepted()
    before = clock.now
    limiter.refused()
    limiter.acquire()
    assert clock.now - before == pytest.approx(1)


@pytest.mark.unit
@pytest.mark.parametrize(("told", "pause"), [(45, 30), (3600, 1)])
def test_a_pause_has_a_limit_whatever_the_provider_says(clock, told, pause):
    limiter = bucket(clock)
    limiter.refused(told)                                  # 3600: the quota of the day, no pause would be long enough
    limiter.acquire()
    assert sum(clock.waits) == pause <= MAX_PAUSE_S == 30


@pytest.mark.unit
def test_a_refusal_never_makes_the_next_request_leave_sooner(clock):
    limiter = bucket(clock, per_minute=20, burst=1)        # one request each 3 s
    limiter.acquire()
    limiter.refused()
    limiter.acquire()
    assert sum(clock.waits) == pytest.approx(3)


@pytest.mark.integration
def test_on_groq_a_refusal_of_the_bucket_is_still_too_many_requests(clock):
    """The SDK turns any error of the HTTP client into a cut connection: the user would be told to check the network."""
    limiter = bucket(clock, per_minute=0.5, burst=1)
    limiter.acquire()
    http = groq_provider.limited_http_client(limiter, transport=httpx.MockTransport(lambda _request: httpx.Response(200)))
    llm = groq_provider.GroqLLMProvider(groq_provider.groq.Groq(api_key="compte-de-test", max_retries=0, http_client=http), "m")
    with pytest.raises(ProviderHTTPError) as refusal:
        llm.complete(USER)
    assert refusal.value.status == 429


@pytest.mark.unit
@pytest.mark.parametrize("value", ["Mon, 28 Dec 2026 03:00:00 GMT", "nan", "inf", ""])
def test_a_retry_after_that_is_not_a_number_of_seconds_is_ignored(value):
    assert rate_limiter.retry_after({"retry-after": value}) is None


@pytest.mark.unit
def test_the_answers_of_one_burst_count_as_one_refusal(clock):
    limiter = bucket(clock)
    for _ in range(5):
        limiter.refused()
    before = clock.now
    limiter.acquire()
    assert clock.now - before == 1                         # not 16


@pytest.mark.unit
def test_after_a_pause_the_requests_leave_one_by_one(clock):
    limiter = bucket(clock)
    limiter.refused(5)
    for _ in range(3):
        limiter.acquire()
    assert clock.waits == [5, 1, 1]                        # not a new burst of ten


@pytest.mark.unit
def test_a_request_already_waiting_also_waits_for_the_pause():
    clock = Clock()
    limiter = bucket(clock, burst=1)
    limiter.acquire()

    def sleep(seconds):
        if not clock.waits:
            limiter.refused(10)                # a 429 arrives while this request waits for its turn
        clock.sleep(seconds)

    limiter._sleep = sleep
    before = clock.now
    limiter.acquire()
    assert clock.now - before == 10


@pytest.mark.unit
def test_nobody_waits_for_ever(clock):
    limiter = bucket(clock, per_minute=1, burst=1)
    limiter.acquire()
    limiter.acquire()                                      # 60 s: the longest wait accepted
    assert sum(clock.waits) == MAX_WAIT_S == 60
    slower = bucket(Clock(), per_minute=0.5, burst=1)
    slower.acquire()
    with pytest.raises(ProviderHTTPError) as refusal:
        slower.acquire()                                   # 120 s
    assert refusal.value.status == 429 and refusal.value.retry_after == MAX_PAUSE_S


@pytest.mark.integration
def test_several_threads_share_the_same_bucket():
    limiter = RateLimiter("test", per_minute=6000, burst=5)          # 5 at once, then 100 a second
    left = []

    def ask():
        limiter.acquire()
        left.append(time.monotonic())

    start = time.monotonic()
    threads = [threading.Thread(target=ask) for _ in range(25)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert len(left) == 25
    assert max(left) - start >= 0.19                       # 20 requests after the burst: 0.2 s


@pytest.mark.security
def test_the_log_has_numbers_only(clock, caplog):
    limiter = bucket(clock)
    with caplog.at_level(logging.INFO, logger=LOGGER):
        limiter.refused(2)
        limiter.acquire()
    assert [record.getMessage() for record in caplog.records] == [
        "rate_limit_pause provider=test delay_s=2.0 refusals=1", "rate_limit_wait provider=test wait_s=2.0"]


# --- on the way to the provider -----------------------------------------------------------------------------------


OK = [piece("Bonjour"), finish()]


@pytest.mark.integration
def test_every_http_request_goes_through_the_bucket_and_a_429_makes_the_others_wait(clock):
    limiter = bucket(clock)
    inner = FakeTransport(FakeStream(status=429, headers={"retry-after": "6"}), FakeStream(lines=sse(*OK)),
                          FakeStream(lines=sse(*OK)))
    send = limited(inner, limiter)
    assert send("https://example.invalid/chat", b"{}", {}, StreamTimeouts()).status == 429
    assert send("https://example.invalid/chat", b"{}", {}, StreamTimeouts()).status == 200
    assert clock.waits == [6]


@pytest.mark.integration
def test_only_a_429_is_a_refusal(clock):
    limiter = bucket(clock)
    send = limited(FakeTransport(FakeStream(status=503), ProviderConnectionError("reset"), FakeStream(lines=sse(*OK))), limiter)
    assert send("u", b"{}", {}, StreamTimeouts()).status == 503
    with pytest.raises(ProviderConnectionError):
        send("u", b"{}", {}, StreamTimeouts())
    send("u", b"{}", {}, StreamTimeouts())
    assert clock.waits == []


@pytest.mark.integration
def test_the_retry_of_the_provider_and_the_pause_are_the_same_wait(clock):
    """The provider waits before it tries again (JAR-02): the bucket must not add its own pause to it."""
    inner = FakeTransport(FakeStream(status=429, headers={"retry-after": "6"}), FakeStream(lines=sse(*OK)))
    llm = TogetherLLMProvider("compte-de-test", "modele", transport=limited(inner, bucket(clock)), sleep=clock.sleep, clock=clock)
    start = clock.now
    assert llm.complete(USER).text == "Bonjour"
    assert clock.now - start == 6


@pytest.mark.integration
def test_groq_requests_go_through_the_bucket_too(clock):
    limiter = bucket(clock)
    answers = [httpx.Response(429, headers={"retry-after": "3"}), httpx.Response(200, json={}), httpx.Response(200, json={})]
    with groq_provider.limited_http_client(limiter, transport=httpx.MockTransport(lambda _request: answers.pop(0))) as client:
        assert [client.get("https://example.invalid").status_code for _ in range(3)] == [429, 200, 200]
    assert clock.waits == [3, 1]


# --- in the application ---------------------------------------------------------------------------------------------


@pytest.fixture
def together(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "together")
    monkeypatch.setenv("TOGETHER_API_KEY", "compte-de-test")
    return monkeypatch


@pytest.mark.integration
def test_every_role_shares_the_bucket_of_the_account(together, clock):
    asked = []
    together.setattr(factory, "http_transport", lambda *_request: asked.append(1) or FakeStream(lines=sse(*OK)))
    shared = bucket(clock, burst=3)
    rate_limiter._LIMITERS["together"] = shared
    for role in ("agents", "recherche", "chat", "orchestrateur"):
        factory.build_llm(role).complete(USER)
    assert len(asked) == 4 and clock.waits == [1.0]        # the fourth one waits for the three others


@pytest.mark.contract
def test_the_groq_client_of_the_application_has_the_bucket(together):
    client = groq_provider.build_groq_client(api_key="compte-de-test")
    hooks = client._client.event_hooks
    assert len(hooks["request"]) == len(hooks["response"]) == 1
    assert client.max_retries == groq_provider.GROQ_MAX_RETRIES


@pytest.mark.unit
def test_the_rate_is_a_setting(together):
    together.delenv("LLM_REQUESTS_PER_MINUTE", raising=False)
    assert config.requests_per_minute() == 60
    together.setenv("LLM_REQUESTS_PER_MINUTE", "30")
    assert limiter_for("together").per_minute == 30
    assert limiter_for("together") is limiter_for("together") is not limiter_for("groq")
    together.setenv("LLM_REQUESTS_PER_MINUTE", "0")
    with pytest.raises(ValueError, match="LLM_REQUESTS_PER_MINUTE"):
        config.requests_per_minute()
