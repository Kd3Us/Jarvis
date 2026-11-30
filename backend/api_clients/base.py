"""Generic HTTP client: inherit from it to add a new API."""

from pathlib import Path
from typing import Any

import httpx


class ApiError(Exception):
    """The API is unreachable or returned an unusable answer."""


class ApiClient:
    """Subclasses set ``base_url`` and override only what their API needs."""

    base_url: str = ""
    timeout_seconds: float = 60

    @classmethod
    def default_headers(cls) -> dict[str, str]:
        """Override to add authentication, for example."""
        return {}

    @classmethod
    def request(
        cls,
        method: str,
        endpoint: str = "",
        query: dict[str, Any] | None = None,
        body: Any = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        try:
            response = httpx.request(
                method,
                cls.build_url(cls.base_url, endpoint),
                params=query,
                json=body,
                headers={**cls.default_headers(), **(headers or {})},
                timeout=cls.timeout_seconds,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as status_error:
            raise ApiError(f"HTTP {status_error.response.status_code} on {endpoint!r}") from status_error
        except httpx.HTTPError as network_error:
            raise ApiError(f"API unreachable: {network_error!r}") from network_error
        return response

    @classmethod
    def get(cls, endpoint: str = "", query: dict[str, Any] | None = None) -> httpx.Response:
        return cls.request("GET", endpoint, query=query)

    @classmethod
    def post(cls, endpoint: str = "", body: Any = None, query: dict[str, Any] | None = None) -> httpx.Response:
        return cls.request("POST", endpoint, query=query, body=body)

    @staticmethod
    def build_url(base_url: str, endpoint: str) -> str:
        return f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}".rstrip("/")

    @staticmethod
    def parse_json(response: httpx.Response) -> Any:
        try:
            return response.json()
        except ValueError as parsing_error:
            raise ApiError("the API did not return valid JSON") from parsing_error

    @staticmethod
    def save_file(content: bytes, output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(content)
