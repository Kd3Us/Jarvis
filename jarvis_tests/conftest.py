"""Shared fixtures. No test may reach the network (MVP-14: external APIs).

- ``urllib.request.urlopen`` and ``http.client`` connections are blocked: the external
  clients and the Together provider see a network error.
- JAR-02: every test runs with ``LLM_PROVIDER=groq`` and without ``TOGETHER_API_KEY``
  (the tests written before Together keep their meaning). A Together test chooses the
  provider explicitly with ``monkeypatch.setenv("LLM_PROVIDER", "together")``.
"""

import http.client
import urllib.request

import pytest


class NetworkBlockedError(OSError):
    """Raised instead of any real HTTP request during the tests."""


def _blocked_urlopen(*_args, **_kwargs):
    raise NetworkBlockedError("network access is blocked during the tests")


def _blocked_connect(*_args, **_kwargs):
    raise NetworkBlockedError("network access is blocked during the tests")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Every ``urllib.request.urlopen`` call and every ``http.client`` connection fails."""
    monkeypatch.setattr(urllib.request, "urlopen", _blocked_urlopen)
    monkeypatch.setattr(http.client.HTTPConnection, "connect", _blocked_connect)


@pytest.fixture(autouse=True)
def groq_provider_by_default(monkeypatch):
    """Existing tests: Groq provider, no Together key (never a real Together call)."""
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.delenv("TOGETHER_API_KEY", raising=False)


@pytest.fixture(autouse=True)
def no_wait_for_the_provider(monkeypatch):
    """QUA-03: the token bucket is shared by the whole process. Each test has its own, too fast to wait for."""
    from providers import rate_limiter

    monkeypatch.setattr(rate_limiter, "_LIMITERS", {})
    monkeypatch.setenv("LLM_REQUESTS_PER_MINUTE", "60000")
