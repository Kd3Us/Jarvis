"""Shared fixtures. No test may reach the network (MVP-14: external APIs)."""

import urllib.request

import pytest


class NetworkBlockedError(OSError):
    """Raised instead of any real HTTP request during the tests."""


def _blocked_urlopen(*_args, **_kwargs):
    raise NetworkBlockedError("network access is blocked during the tests")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Every ``urllib.request.urlopen`` call fails: the external clients see a network error."""
    monkeypatch.setattr(urllib.request, "urlopen", _blocked_urlopen)
