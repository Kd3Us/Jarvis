"""Human approval gate: one decision per request, never changed afterwards."""

from __future__ import annotations


class ApprovalGate:
    def __init__(self) -> None:
        raise NotImplementedError

    def request(self, description: str) -> str:
        raise NotImplementedError

    def status(self, request_id: str) -> str:
        raise NotImplementedError

    def approve(self, request_id: str) -> None:
        raise NotImplementedError

    def reject(self, request_id: str) -> None:
        raise NotImplementedError
