"""GET a JSON object from a public API, with the standard library only (MVP-14).

One attempt, a 5-second timeout, and a single exception type: ``ExternalApiError``
with a short ``code`` (for the logs) and a short French ``reason`` (for the model).
Neither contains the URL, the parameters or the answer.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_TIMEOUT_SECONDS = 5
MAX_RESPONSE_BYTES = 1_000_000
USER_AGENT = "jarvis-demo"  # generic client name, no contact detail


class ExternalApiError(Exception):
    """The API could not give a usable answer (timeout, network, HTTP error, unreadable answer)."""

    def __init__(self, code: str, reason: str) -> None:
        super().__init__(reason)
        self.code = code
        self.reason = reason


def _http_error(status: int) -> ExternalApiError:
    if status == 429:
        return ExternalApiError("rate_limit", "trop de requêtes (HTTP 429)")
    return ExternalApiError(f"http_{status}", f"erreur HTTP {status}")


def _is_timeout(error: BaseException) -> bool:
    return isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError)


def _read(request: urllib.request.Request, timeout: float) -> bytes:
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:  # subclass of URLError: checked first
        exc.close()
        raise _http_error(exc.code) from None
    except OSError as exc:  # URLError, TimeoutError, connection errors
        if _is_timeout(exc):
            raise ExternalApiError("timeout", "délai dépassé") from None
        raise ExternalApiError("network", "réseau indisponible") from None


def _decode(body: bytes) -> dict[str, Any]:
    if len(body) > MAX_RESPONSE_BYTES:
        raise ExternalApiError("invalid", "réponse trop grande")
    if not body.strip():
        raise ExternalApiError("empty", "réponse vide")
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ExternalApiError("invalid", "réponse illisible") from None
    if not isinstance(data, dict):
        raise ExternalApiError("invalid", "réponse illisible")
    return data


def get_json(base_url: str, path: str, params: dict[str, Any],
             timeout: float = DEFAULT_TIMEOUT_SECONDS) -> dict[str, Any]:
    """GET ``base_url + path`` with the encoded ``params``; return the decoded JSON object."""
    url = f"{base_url}{path}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    return _decode(_read(request, timeout))
