"""The one analysis of the React screen API: started in a thread, kept in memory.

- One analysis at a time: starting, loading or deciding while one runs raises ``Busy``.
- One chat question at a time: while it runs, starting, loading, deciding, resetting the
  conversation or asking again raises ``ChatBusy`` (a ``Busy``).
- The last uploaded PDF and the text extracted from it are kept in memory (``documents``), never written: the
  screen opens the page of a figure (UX-04) and the chat reads the text again, until the next analysis, a
  loaded analysis or the API stops.
- The analysis model is built once, on the first analysis, by ``llm_factory``; the chat
  model once, on the first question, by ``chat_llm_factory``. With ``role_llms_factory``
  (JAR-02, real providers only), the orchestrator and each specialist use the model of
  their role (``run_analysis(llm_for_role=...)``), built at the same time.
- The chat memory is emptied by a new analysis, a loaded analysis or « Nouvelle conversation ». A loaded project
  (UX-05) brings its past conversation back, on the screen only: the model never reads it.
- No automatic retry: a failed analysis stays failed until the user starts a new one.
- BEN-01: ``start`` may get a typed SIREN / SIRET and a typed NAF code (checked by the API before).
  The worker reads the SIREN and the « Entreprise fictive » flag of the PDF, then chooses the NAF
  code (``agents.naf_choice.choose_naf``, lookup with ``company_lookup``) before the analysis.
- INT-01 (D36): with ``sheet_reader``, the worker reads the balance sheet of the PDF first (one step of the
  progress, on the model of the specialists), then the agents work from it, with ``SCREEN_RULES``. A
  reading that fails, whatever the reason, never stops the analysis: ``run_analysis`` gets the reason and
  « Limites » say it. Its calls and tokens are part of the totals.
- QUA-05 (D46): 24 hours at most after the data arrived, everything is forgotten (``purge``, called every
  minute by ``services.retention`` and before each answer). An analysis or a question in progress ends first.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import config
from agents.chat import ChatMemory, Exchange
from agents.documents import Document, load_document
from agents.finding_rules import SCREEN_RULES
from agents.naf_choice import NafChoice, choose_naf
from agents.orchestrator import AnalysisResult, run_analysis
from analysis_view import GENERIC_ERROR_MESSAGE, ProgressLLM
from extraction.document_company import read_document_company
from providers.base import LLMProvider
from services.balance_sheet_reader import READ_FAILED, STEP_NAME, SheetReading
from services.company_lookup import CompanyLookup
from services.error_translator import ErrorCode
from services.retention import Moment, age_seconds, now, retention_seconds

log = logging.getLogger("echo.api")

REQUEST = ("Voici le bilan de mon entreprise. "
           "Dis-moi ce qui va bien, ce qui va mal et quoi faire.")   # same request as backend/app.py

# (file name, PDF bytes, model) -> the normalized balance sheet or the reason why there is none
SheetReader = Callable[[str, bytes, LLMProvider], SheetReading]

STATUS_EMPTY, STATUS_RUNNING, STATUS_DONE = "vide", "en_cours", "terminee"

CHAT_REASON_RUNNING = "Une analyse est en cours : la discussion s'ouvre quand elle est terminée."
CHAT_REASON_EMPTY = "Lancez une analyse ou chargez-en une pour discuter de son compte rendu."
CHAT_REASON_FAILED = "L'analyse s'est arrêtée sur une erreur : relancez-la avant d'en discuter."


class Busy(Exception):
    """An analysis is running: nothing else may change the session meanwhile."""


class ChatBusy(Busy):
    """A chat question is running: nothing else may change the session meanwhile."""


class NoAnalysis(Exception):
    """No analysis result to discuss."""


class AnalysisFailed(Exception):
    """The analysis stopped on an error: it cannot be discussed."""


def _add_reading_cost(result: AnalysisResult, reading: SheetReading) -> None:
    """The calls and tokens of the extraction join the totals of the analysis (INT-01)."""
    state = result.state
    totals = [state.usage] if result.usage is state.usage else [state.usage, result.usage]
    for usage in totals:
        usage.prompt_tokens += reading.usage.prompt_tokens
        usage.completion_tokens += reading.usage.completion_tokens
    state.usage_by_agent[STEP_NAME] = reading.usage
    state.calls_by_agent[STEP_NAME] = reading.calls
    state.llm_calls += reading.calls
    result.llm_calls += reading.calls


class AnalysisSession:
    def __init__(self, llm_factory: Callable[[], LLMProvider],
                 chat_llm_factory: Callable[[], LLMProvider] | None = None,
                 role_llms_factory: Callable[[], Callable[[str], LLMProvider]] | None = None,
                 company_lookup: CompanyLookup | None = None,
                 sheet_reader: SheetReader | None = None) -> None:
        self._lock = threading.Lock()
        self.company_lookup = company_lookup or CompanyLookup()
        self._sheet_reader = sheet_reader
        self._llm_factory = llm_factory
        self._llm: LLMProvider | None = None
        self._role_llms_factory = role_llms_factory
        self._llm_for_role: Callable[[str], LLMProvider] | None = None
        self._chat_llm_factory = chat_llm_factory
        self._chat_llm: LLMProvider | None = None
        self.status = STATUS_EMPTY
        self.document_name: str | None = None
        self.progress: list[dict[str, Any]] = []
        self.result: AnalysisResult | None = None
        self.documents: list[Document] = []   # text of the last uploaded PDF, for the chat
        self.memory = ChatMemory()
        self.chat_running = False
        self._started = 0.0
        self._finished = 0.0
        self.now = now   # both clocks; replaced in the tests
        self._received: Moment | None = None   # when the PDF or the saved analysis arrived

    # --- retention (QUA-05) -------------------------------------------------------------------

    def _forget_if_expired(self) -> bool:
        """Delete everything once the delay is over. Call with the lock held."""
        if self._received is None or self.status == STATUS_RUNNING or self.chat_running:
            return False
        if age_seconds(self._received, self.now()) < retention_seconds():
            return False
        self.status = STATUS_EMPTY
        self.document_name = None
        self.progress = []
        self.result = None
        self.documents = []
        self.memory.reset()
        self._received = None
        log.info("session_expired hours=%g", retention_seconds() / 3600)
        return True

    def purge(self) -> bool:
        """True when expired data was deleted."""
        with self._lock:
            return self._forget_if_expired()

    def _expires_at(self) -> str | None:
        """The hour of the deletion (ISO 8601, UTC). Call with the lock held."""
        if self._received is None:
            return None
        current = self.now()
        left = retention_seconds() - age_seconds(self._received, current)
        return datetime.fromtimestamp(current.wall + left, UTC).isoformat(timespec="seconds")

    # --- read ---------------------------------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        """A consistent copy of the state, safe to read while the worker writes."""
        with self._lock:
            self._forget_if_expired()
            if self.status == STATUS_EMPTY:
                elapsed = 0.0
            else:
                end = time.monotonic() if self.status == STATUS_RUNNING else self._finished
                elapsed = end - self._started
            return {"status": self.status, "document_name": self.document_name, "document_viewable": bool(self.documents),
                    "progress": [dict(step) for step in self.progress], "result": self.result,
                    "elapsed_s": round(max(elapsed, 0.0), 1), "expires_at": self._expires_at()}

    def pdf(self, name: str | None = None) -> bytes | None:
        """The PDF of the analysis (UX-04); None for a loaded analysis, once it is forgotten, or when it is not ``name``
        (another tab started another analysis)."""
        with self._lock:
            return self.documents[0].data if self.documents and name in (None, self.documents[0].info.name) else None

    @property
    def running(self) -> bool:
        with self._lock:
            return self.status == STATUS_RUNNING

    def _check_idle(self) -> None:
        """Raise ``Busy`` (analysis) or ``ChatBusy`` (question). Call with the lock held."""
        if self.status == STATUS_RUNNING:
            raise Busy()
        if self.chat_running:
            raise ChatBusy()

    def ensure_idle(self) -> None:
        """Raise ``Busy`` or ``ChatBusy`` if an analysis or a question is running."""
        with self._lock:
            self._check_idle()

    # --- new analysis -------------------------------------------------------------------------

    def get_llm(self) -> LLMProvider:
        """Build the model once. Raises what the factory raises (the caller shows a readable message)."""
        with self._lock:
            if self._llm is None:
                self._llm = self._llm_factory()
                if self._role_llms_factory is not None:
                    self._llm_for_role = self._role_llms_factory()
            return self._llm

    def start(self, name: str, data: bytes, llm: LLMProvider, siren: str | None = None,
              code_naf: str | None = None) -> None:
        """Clear the previous result and run the analysis in a background thread.

        ``data`` was checked by ``check_upload``: its text is extracted again here and kept
        for the chat with the file itself (UX-04), in memory only.
        """
        documents = [load_document(name, data)]
        with self._lock:
            self._check_idle()
            self.status = STATUS_RUNNING
            self.document_name = name
            self.progress = []
            self.result = None   # a new PDF: the previous result and its approval are gone
            self.documents = documents
            self.memory.reset()
            self._received = self.now()
            self._started = time.monotonic()
        worker = threading.Thread(target=self._run, args=(name, data, llm, siren, code_naf),
                                  name="echo-analysis", daemon=True)
        worker.start()

    def _on_progress(self, agent: str, call_number: int) -> None:
        with self._lock:
            self.progress.append({"agent": agent, "call_number": call_number})

    def _on_tools(self, call_number: int, tools: list[str]) -> None:
        """Add the tools the model asked for to its progress entry (absent until it answers)."""
        with self._lock:
            for step in reversed(self.progress):
                if step["call_number"] == call_number:
                    step["tools"] = list(tools)
                    return

    def _naf_choice(self, data: bytes, siren: str | None, code_naf: str | None) -> NafChoice | None:
        """NAF choice of the analysis (BEN-01). None, the former behavior, when it brings nothing
        (the agent proposes and there is no sentence) or fails unexpectedly."""
        try:
            document = read_document_company(data) if code_naf is None else None
            choice = choose_naf(code_naf, siren, document, self.company_lookup)
        except Exception as exc:  # noqa: BLE001 - the analysis goes on with the agent's proposal
            log.error("naf_choice_failed error=%s", type(exc).__name__)
            return None
        return choice if choice.code is not None or choice.limits else None

    def _read_balance_sheet(self, name: str, data: bytes, progress: ProgressLLM) -> SheetReading | None:
        """The normalized balance sheet of the PDF (INT-01), or why there is none; None without reader."""
        if self._sheet_reader is None:
            return None
        try:
            model = progress.llm if self._llm_for_role is None else self._llm_for_role(config.ROLE_AGENTS)
            return self._sheet_reader(name, data, progress.wrap(model, agent=STEP_NAME))
        except Exception as exc:  # noqa: BLE001 - the analysis goes on from the document
            log.error("balance_sheet_reader_crashed error=%s", type(exc).__name__)
            return SheetReading(reason=READ_FAILED)

    def _run(self, name: str, data: bytes, llm: LLMProvider, siren: str | None = None,
             code_naf: str | None = None) -> None:
        try:
            naf_choice = self._naf_choice(data, siren, code_naf)
            progress = ProgressLLM(llm, self._on_progress, on_tools=self._on_tools)
            roles = self._llm_for_role
            llm_for_role = (lambda role: progress.wrap(roles(role))) if roles is not None else None
            extra: dict[str, Any] = {"naf_choice": naf_choice} if naf_choice is not None else {}
            reading = self._read_balance_sheet(name, data, progress)
            if reading is not None:
                extra |= {"balance_sheet": reading.balance_sheet, "balance_sheet_reason": reading.reason,
                          "rules": SCREEN_RULES}
            result = run_analysis(REQUEST, progress, documents={name: data}, llm_for_role=llm_for_role, **extra)
            if reading is not None:
                _add_reading_cost(result, reading)
                result.balance_sheet = reading.balance_sheet
        except Exception as exc:  # noqa: BLE001 - run_analysis raises only on a programming error
            log.error("analysis_crashed error=%s", type(exc).__name__)
            result = AnalysisResult(answer=GENERIC_ERROR_MESSAGE, error_code=ErrorCode.UNKNOWN.value)
        with self._lock:
            self.result = result
            self.status = STATUS_DONE
            self._finished = time.monotonic()
            duration_ms = round((self._finished - self._started) * 1000)   # as seen by the screen
        log.info("analysis_done error_code=%s calls=%s duration_ms=%d",
                 result.error_code or "-", result.llm_calls, duration_ms)

    # --- saved analysis and decisions ---------------------------------------------------------

    def load(self, result: AnalysisResult, name: str | None = None, exchanges: list[Exchange] | None = None) -> None:
        """Show a saved analysis (no model call), with the past conversation of a project (UX-05). It has no document
        text to read again."""
        with self._lock:
            self._check_idle()
            self.status = STATUS_DONE
            self.document_name = name
            self.progress = []
            self.result = result
            self.documents = []
            self.memory.reset()
            self._received = self.now()
            self._started = self._finished = time.monotonic()
            self.memory.restore(exchanges or [])

    def exchanges(self, result: AnalysisResult) -> list[Exchange]:
        """The conversation about ``result`` (UX-05). Raises ``Busy`` if another analysis has just taken its place."""
        with self._lock:
            if self.result is not result:
                raise Busy()
            return self.memory.exchanges()

    def decide(self, decision: Callable[[Any, int], Any], index: int) -> AnalysisResult | None:
        """Apply ``approve`` or ``reject`` to the current result. Returns None if there is none."""
        with self._lock:
            self._check_idle()
            self._forget_if_expired()
            if self.result is None:
                return None
            decision(self.result.state, index)
            return self.result

    # --- chat ---------------------------------------------------------------------------------

    def _chat_reason(self) -> str | None:
        """Why the current analysis cannot be discussed, or None. Call with the lock held."""
        if self.status == STATUS_RUNNING:
            return CHAT_REASON_RUNNING
        if self.result is None:
            return CHAT_REASON_EMPTY
        if self.result.error_code:
            return CHAT_REASON_FAILED
        return None

    def chat_snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._forget_if_expired()
            reason = self._chat_reason()
            return {"available": reason is None, "reason": reason, "busy": self.chat_running,
                    "document_readable": bool(self.documents), "messages": self.memory.display()}

    def get_chat_llm(self) -> LLMProvider:
        """Build the chat model once. Raises what the factory raises (the caller shows a readable message)."""
        with self._lock:
            if self._chat_llm is None:
                if self._chat_llm_factory is None:
                    raise RuntimeError("no chat model factory")
                self._chat_llm = self._chat_llm_factory()
            return self._chat_llm

    def begin_chat(self) -> tuple[AnalysisResult, list[Document]]:
        """Mark one question as running and return what it may read. Always pair with ``end_chat``."""
        with self._lock:
            self._check_idle()
            self._forget_if_expired()
            if self.result is None:
                raise NoAnalysis()
            if self.result.error_code:
                raise AnalysisFailed()
            self.chat_running = True
            return self.result, list(self.documents)

    def end_chat(self) -> None:
        with self._lock:
            self.chat_running = False

    def reset_chat(self) -> None:
        """« Nouvelle conversation »."""
        with self._lock:
            if self.chat_running:
                raise ChatBusy()
            self.memory.reset()
