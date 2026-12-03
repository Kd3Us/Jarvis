"""Human approval gate: one decision per request, never changed afterwards."""

from __future__ import annotations

import uuid

from agents.errors import ApprovalNotPendingError

PENDING, APPROVED, REJECTED = "pending", "approved", "rejected"


class ApprovalGate:
    def __init__(self) -> None:
        self._requests: dict[str, dict] = {}

    def request(self, description: str) -> str:
        request_id = uuid.uuid4().hex
        self._requests[request_id] = {"description": description, "status": PENDING}
        return request_id

    def status(self, request_id: str) -> str:
        if request_id not in self._requests:
            raise ApprovalNotPendingError()
        return self._requests[request_id]["status"]

    def approve(self, request_id: str) -> None:
        self._decide(request_id, APPROVED)

    def reject(self, request_id: str) -> None:
        self._decide(request_id, REJECTED)

    def _decide(self, request_id: str, status: str) -> None:
        if self._requests.get(request_id, {}).get("status") != PENDING:
            raise ApprovalNotPendingError()
        self._requests[request_id]["status"] = status
