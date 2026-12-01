"""The one analysis of the React screen API: started in a thread, kept in memory.

- One analysis at a time: starting, loading or deciding while one runs raises ``Busy``.
- The PDF bytes live only in the worker thread's arguments: never written, dropped at the end.
- The model is built once, on the first analysis, by the injected ``llm_factory``.
- No automatic retry: a failed analysis stays failed until the user starts a new one.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any

from agents.orchestrator import AnalysisResult, run_analysis
from analysis_view import GENERIC_ERROR_MESSAGE, ProgressLLM
from providers.base import LLMProvider
from services.error_translator import ErrorCode

log = logging.getLogger("jarvis.api")

REQUEST = ("Voici le bilan de mon entreprise. "
           "Dis-moi ce qui va bien, ce qui va mal et quoi faire.")   # same request as backend/app.py

STATUS_EMPTY, STATUS_RUNNING, STATUS_DONE = "vide", "en_cours", "terminee"


class Busy(Exception):
    """An analysis is running: nothing else may change the session meanwhile."""


class AnalysisSession:
    def __init__(self, llm_factory: Callable[[], LLMProvider]) -> None:
        self._lock = threading.Lock()
        self._llm_factory = llm_factory
        self._llm: LLMProvider | None = None
        self.status = STATUS_EMPTY
        self.document_name: str | None = None
        self.progress: list[dict[str, Any]] = []
        self.result: AnalysisResult | None = None
        self._started = 0.0
        self._finished = 0.0

    # --- read ---------------------------------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        """A consistent copy of the state, safe to read while the worker writes."""
        with self._lock:
            if self.status == STATUS_EMPTY:
                elapsed = 0.0
            else:
                end = time.monotonic() if self.status == STATUS_RUNNING else self._finished
                elapsed = end - self._started
            return {"status": self.status, "document_name": self.document_name,
                    "progress": list(self.progress), "result": self.result,
                    "elapsed_s": round(max(elapsed, 0.0), 1)}

    @property
    def running(self) -> bool:
        with self._lock:
            return self.status == STATUS_RUNNING

    # --- new analysis -------------------------------------------------------------------------

    def get_llm(self) -> LLMProvider:
        """Build the model once. Raises what the factory raises (the caller shows a readable message)."""
        with self._lock:
            if self._llm is None:
                self._llm = self._llm_factory()
            return self._llm

    def start(self, name: str, data: bytes, llm: LLMProvider) -> None:
        """Clear the previous result and run the analysis in a background thread."""
        with self._lock:
            if self.status == STATUS_RUNNING:
                raise Busy()
            self.status = STATUS_RUNNING
            self.document_name = name
            self.progress = []
            self.result = None   # a new PDF: the previous result and its approval are gone
            self._started = time.monotonic()
        worker = threading.Thread(target=self._run, args=(name, data, llm), name="jarvis-analysis", daemon=True)
        worker.start()

    def _on_progress(self, agent: str, call_number: int) -> None:
        with self._lock:
            self.progress.append({"agent": agent, "call_number": call_number})

    def _run(self, name: str, data: bytes, llm: LLMProvider) -> None:
        try:
            result = run_analysis(REQUEST, ProgressLLM(llm, self._on_progress), documents={name: data})
        except Exception as exc:  # noqa: BLE001 - run_analysis raises only on a programming error
            log.error("analysis_crashed error=%s", type(exc).__name__)
            result = AnalysisResult(answer=GENERIC_ERROR_MESSAGE, error_code=ErrorCode.UNKNOWN.value)
        with self._lock:
            self.result = result
            self.status = STATUS_DONE
            self._finished = time.monotonic()
        log.info("analysis_done error_code=%s calls=%s", result.error_code or "-", result.llm_calls)

    # --- saved analysis and decisions ---------------------------------------------------------

    def load(self, result: AnalysisResult, name: str | None = None) -> None:
        """Show a saved analysis (no model call)."""
        with self._lock:
            if self.status == STATUS_RUNNING:
                raise Busy()
            self.status = STATUS_DONE
            self.document_name = name
            self.progress = []
            self.result = result
            self._started = self._finished = time.monotonic()

    def decide(self, decision: Callable[[Any, int], Any], index: int) -> AnalysisResult | None:
        """Apply ``approve`` or ``reject`` to the current result. Returns None if there is none."""
        with self._lock:
            if self.status == STATUS_RUNNING:
                raise Busy()
            if self.result is None:
                return None
            decision(self.result.state, index)
            return self.result
