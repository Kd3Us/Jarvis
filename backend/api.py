"""Echo React screen API (FastAPI): a thin layer over the existing analysis code.

Run from the repo root:  python backend/api.py   (listens on 127.0.0.1:8000 only)

- Business logic stays in ``agents`` and ``analysis_view``: this file only checks the
  request, calls them and turns their result into JSON. Contract: docs/API_CONTRACT.md.
- Local only: unknown Host refused (DNS rebinding), any Origin other than the local
  frontend refused, every POST needs ``X-Echo: 1`` (forces a CORS preflight).
- The PDF is read from the raw body into memory (multipart would spool it to disk).
  ``POST /api/analysis/document`` (UX-04) gives it back, to open the page a figure comes from.
- Human validation is enforced here: no report until the export is approved.
- Text from the model, the PDF or a saved file goes out as plain JSON strings.
- Chat about the finished analysis (``agents/chat.py``): read-only tools, one question at
  a time; while it runs every state-changing POST gets ``409 chat_busy``.
- The served ``app`` preloads the embeddings model of ``rechercher_rag`` in a background
  thread at start (MVP-20); ``create_app()`` alone does not (tests).
- Voice (CTR-04): ``/api/voice/transcribe`` (raw audio body) and ``/api/voice/speak`` (JSON).
  ``VOICE_STUB=1`` serves fixed answers marked ``stub: true``; otherwise the injected
  ``voice_provider_factory``, else the real provider of the route (``backend/voice/``), else
  ``501 not_implemented`` before the body is read. Neither the audio nor any text is logged or
  written to disk.
- Company (BEN-01): ``POST /api/company`` with ``{"id": "…"}`` (in the body, never in the URL)
  looks a SIREN / SIRET up in the API Recherche d'entreprises (codes and INSEE labels, never a
  name); ``POST /api/analysis`` accepts the
  optional ``X-Echo-Siren`` and ``X-Echo-Naf``, checked before the analysis starts. The server
  does the lookup itself, in the analysis thread. The identifier is never logged.
- End to end (INT-01): with the real providers, the balance sheet of the PDF is read before the agents
  (``services.balance_sheet_reader``, in the analysis thread). The routes that return the analysis take
  ``?contract=2`` (the React screen): the CTR-02 format when the analysis has figures computed by the
  code (``analysis_v2``), else v1, the default.
- Project file (UX-05): ``GET /api/project/export`` gives the analysis, its balance sheet and the conversation in one
  file; ``POST /api/project/import`` loads it again. A file that is refused changes nothing on the screen.
"""

from __future__ import annotations

import base64
import json
import logging
import math
import sys
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote

BACKEND = Path(__file__).resolve().parent
if str(BACKEND) not in sys.path:  # `python backend/api.py` from the repo root
    sys.path.insert(0, str(BACKEND))

import groq
from agents import image_chat
from agents.agent import approve, reject
from agents.chat import (
    MAX_QUESTION_CHARS,
    answer_question,
    build_chat_context,
    build_chat_llm,
    chat_rate_limit_message,
    check_question,
)
from agents.chat_stream import ChatListener, LiveLLM
from agents.documents import MAX_DOCUMENT_BYTES, safe_name
from agents.errors import ApprovalNotPendingError
from agents.findings import FICTITIOUS_SOURCE_PREFIX, Finding
from agents.naf_choice import (
    InvalidNafCode,
    UnknownNafCode,
    describe_naf,
    validate_naf_code,
)
from agents.orchestrator import AnalysisResult
from agents.project_file import (
    MAX_PROJECT_BYTES,
    NOTHING_TO_EXPORT_MESSAGE,
    Project,
    ProjectRefused,
    dumps_project,
    loads_project,
)
from agents.report import REPORT_FILE_NAME, build_report_markdown
from agents.saved_analysis import dumps_analysis, loads_analysis
from analysis_v2 import result_v2
from analysis_view import (
    FICTITIOUS_LABEL,
    FINDING_GROUPS,
    GENERIC_ERROR_MESSAGE,
    TOGETHER_AUTH_MESSAGE,
    answer_text,
    auth_message,
    check_upload,
    error_message,
    fictitious_notice,
    grouped_findings,
    is_saved,
    pending_rows,
    report_available,
    setup_error_message,
    trace_journal,
    trace_problems,
    trace_rows,
)
from api_session import (
    STATUS_RUNNING,
    AnalysisFailed,
    AnalysisSession,
    Busy,
    ChatBusy,
    NoAnalysis,
    SheetReader,
)
from chat_events import event_response, wants_events
from config import tts_voice, voice_stub_enabled
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from providers.base import LLMProvider
from providers.errors import ProviderError
from services import simulation
from services.balance_sheet_reader import read_balance_sheet
from services.cited_page import open_at
from services.company_lookup import (
    CompanyLookup,
    CompanyLookupError,
    InvalidIdentifier,
    normalize_identifier,
)
from services.error_translator import ErrorCode, translate
from services.retention import RetentionWatch, privacy_notice, retention_seconds
from services.temp_files import purge_expired_files
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from voice.audio import (
    AudioFormatError,
    is_accepted_type,
    matches_type,
    media_type,
    wav_duration_ms,
)
from voice.contract import (
    AUDIO_WAV,
    DEFAULT_SPEECH_FORMAT,
    LANGUAGE,
    MAX_AUDIO_BYTES,
    MAX_AUDIO_MS,
    MAX_SPEAK_BYTES,
    SPEECH_FORMATS,
    VoiceProvider,
    check_speak_text,
)
from voice.stt import build_transcriber
from voice.stub import StubVoiceProvider
from voice.tts import build_speaker, has_words

log = logging.getLogger("echo.api")

HOST = "127.0.0.1"
PORT = 8000
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
FRONTEND_ORIGINS = ["http://127.0.0.1:5173", "http://localhost:5173"]
ECHO_HEADER = "x-echo"
FILENAME_HEADER = "x-echo-filename"
SIREN_HEADER = "x-echo-siren"
NAF_HEADER = "x-echo-naf"
MAX_SAVED_BYTES = 2 * 1024 * 1024
MAX_SOURCE_BYTES = 4 * 1024
MAX_LABEL_CHARS = 500
MAX_CHAT_BYTES = 8 * 1024
MAX_COMPANY_BYTES = 1024
MAX_SIMULATION_BYTES = 1024
_MIB = 1024 * 1024

REPO_ROOT = BACKEND.parent
EXAMPLE_FILE = REPO_ROOT / "data" / "analyse_exemple_fictive.json"
SAVED_FILE_NAME = "analyse_echo.json"
PROJECT_FILE_NAME = "projet_echo.json"
ACCOUNT_ERROR_CODES = frozenset({ErrorCode.CREDIT_EXHAUSTED, ErrorCode.MODEL_ACCESS_DENIED, ErrorCode.MODEL_NOT_FOUND})
DECISION_ERROR_MESSAGE = "Action impossible : elle n'a pas pu être exécutée."
Contract = Literal["1", "2"]   # query parameter of the routes that return the analysis (INT-01)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def build_default_llm() -> LLMProvider:
    """The real provider of the orchestrator (LLM_PROVIDER): reads the .env only when the first
    analysis starts. A missing key raises a readable ValueError."""
    from dotenv import load_dotenv
    from providers.factory import build_llm

    load_dotenv(REPO_ROOT / ".env")
    return build_llm("orchestrateur")


def build_default_role_llms():
    """``role -> provider`` of the real providers (one per role, built once), JAR-02."""
    from providers.factory import RoleLLMs

    return RoleLLMs()


def preload_rag_in_background() -> None:
    """Load the .env (``ECHO_EMBEDDINGS_OFFLINE``), then build the RAG tool in a daemon thread."""
    from dotenv import load_dotenv
    from tools.rag import start_rag_preload

    load_dotenv(REPO_ROOT / ".env")
    start_rag_preload()


def build_default_chat_llm() -> LLMProvider:
    """The chat's own provider (2 retries at most): reads the .env on the first question."""
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
    return build_chat_llm()


def build_default_image_llm() -> LLMProvider:
    """The provider of the questions about an image (REV-02): reads the .env on the first one."""
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
    return image_chat.build_image_llm()


# --- chat errors ------------------------------------------------------------------------------


def chat_provider_error(exc: Exception) -> ApiError:
    """A failed question as a readable HTTP error. Never the raw text of the provider."""
    error = translate(exc)
    if error.code == ErrorCode.RATE_LIMIT:
        return ApiError(429, "rate_limited", chat_rate_limit_message())
    if error.code == ErrorCode.AUTH_INVALID:
        return ApiError(502, "provider_error", auth_message())
    if error.code in ACCOUNT_ERROR_CODES:   # Together: credit, model access, unknown model
        return ApiError(502, "provider_error", error.user_message)
    if error.code == ErrorCode.PROVIDER_TIMEOUT:
        return ApiError(504, "timeout", error.user_message)
    if error.code == ErrorCode.PROVIDER_UNAVAILABLE:
        return ApiError(503, "provider_unavailable", error.user_message)
    if isinstance(exc, (groq.APIError, ProviderError)):
        return ApiError(502, "provider_error", "Le modèle a refusé la question ou mal répondu : renvoyez-la.")
    return ApiError(500, "internal_error", GENERIC_ERROR_MESSAGE)


# A recorder stopped at 60 s gives a little more than 60 s of sound
AUDIO_MS_MARGIN = 1000
VOICE_RATE_LIMIT_MESSAGE = "Le service vocal est très demandé : réessayez dans un instant."
VOICE_UNAVAILABLE_MESSAGE = "La voix n'est pas encore disponible."
# The voice is always on Together, whatever LLM_PROVIDER is: its errors name its own variables
VOICE_MODEL_MESSAGE = ("Modèle vocal introuvable : vérifiez STT_MODEL (dictée) et TTS_MODEL (lecture) "
                       "dans le fichier .env.")


def voice_provider_error(exc: Exception) -> ApiError:
    """A failed voice call as a readable HTTP error (same codes as the chat). Never the raw text."""
    error = translate(exc)
    if error.code == ErrorCode.RATE_LIMIT:
        return ApiError(429, "rate_limited", VOICE_RATE_LIMIT_MESSAGE)
    if error.code == ErrorCode.AUTH_INVALID:
        return ApiError(502, "provider_error", TOGETHER_AUTH_MESSAGE)
    if error.code == ErrorCode.MODEL_NOT_FOUND:
        return ApiError(502, "provider_error", VOICE_MODEL_MESSAGE)
    if error.code in ACCOUNT_ERROR_CODES:
        return ApiError(502, "provider_error", error.user_message)
    if error.code == ErrorCode.PROVIDER_TIMEOUT:
        return ApiError(504, "timeout", error.user_message)
    if error.code == ErrorCode.PROVIDER_UNAVAILABLE:
        return ApiError(503, "provider_unavailable", error.user_message)
    if isinstance(exc, (groq.APIError, ProviderError)):
        return ApiError(502, "provider_error", "Le service vocal a refusé la demande ou mal répondu : réessayez.")
    return ApiError(500, "internal_error", GENERIC_ERROR_MESSAGE)


# --- JSON views -------------------------------------------------------------------------------


def _finding_json(row: dict, finding: Finding) -> dict[str, Any]:
    """One v1 finding. UX-10: ``indicator_id`` (id or null) lets the screen show its plain texts."""
    source = row["Source"]
    return {
        "texte": row["Constat"],
        "source": source,
        "source_affichee": source.removeprefix(FICTITIOUS_SOURCE_PREFIX),
        "chiffre": row["Chiffre"] or None,
        "formule": row["Formule"] or None,
        "agent": row["Agent"],
        "fictive": row["Données"] == FICTITIOUS_LABEL,
        "indicator_id": finding.indicator_id or None,
    }


def _group_json(result: AnalysisResult, finding_type: str, rows: list[dict]) -> list[dict[str, Any]]:
    """The rows of one group, with the findings they come from (same filter, same order)."""
    findings = [f for f in result.findings if f.type == finding_type]
    return [_finding_json(row, finding) for row, finding in zip(rows, findings, strict=True)]


def _saved_notice(result: AnalysisResult) -> str | None:
    if not is_saved(result):
        return None
    first = result.answer.split("\n\n", 1)[0]
    return first.removeprefix(">").replace("**", "").strip()


def _common_json(result: AnalysisResult) -> dict[str, Any]:
    """The fields v1 and v2 share."""
    message = error_message(result)
    return {
        "saved": is_saved(result),
        "saved_notice": _saved_notice(result),
        "error": {"code": result.error_code, "message": message} if message else None,
        "incomplete": result.incomplete,
        "fictitious_agents": list(result.fictitious_agents),
        "fictitious_notice": fictitious_notice(result),
        "report_available": report_available(result),
        "can_save": not result.error_code and not result.incomplete,
        # QUA-01: each step also carries its journal (attempt, error code); arguments are a summary
        "trace": [
            {"number": row["N°"], "agent": row["Agent"], "event": row["Événement"], "tool": row["Outil"],
             "arguments": row["Arguments"], "duration_ms": row["Durée (ms)"], **entry}
            for row, entry in zip(trace_rows(result), trace_journal(result), strict=True)
        ],
        "trace_problems": trace_problems(result),
        "llm_calls": result.llm_calls,
        "total_tokens": result.usage.total_tokens,
        "documents": [{"name": d.name, "pages": d.pages} for d in result.documents],
    }


def result_json(result: AnalysisResult, contract: Contract = "1") -> dict[str, Any]:
    """The result in v1, or in v2 when it is asked for and says as much (``analysis_v2``)."""
    common = _common_json(result)
    served = result_v2(result, common) if contract == "2" else None
    if served is not None:
        return served
    return {
        **common,
        "answer": answer_text(result),
        "groups": [
            {"type": finding_type, "title": title, "findings": _group_json(result, finding_type, rows)}
            for (finding_type, _), (title, rows) in zip(FINDING_GROUPS, grouped_findings(result), strict=True)
        ],
        "pending": [
            {"index": row["N°"], "agent": row["Agent"], "tool": row["Outil"], "arguments": row["Arguments"],
             "status": row["Statut"]}
            for row in pending_rows(result)
        ],
    }


def view_json(session: AnalysisSession, contract: Contract = "1") -> dict[str, Any]:
    snap = session.snapshot()
    result = snap["result"]
    return {
        "status": snap["status"],
        "elapsed_s": snap["elapsed_s"],
        "document": {"name": snap["document_name"], "viewable": snap["document_viewable"]} if snap["document_name"] else None,
        "progress": snap["progress"],
        "result": result_json(result, contract) if result is not None else None,
        "expires_at": snap["expires_at"],
    }


# --- request checks ---------------------------------------------------------------------------


def _media_type(request: Request) -> str:
    return request.headers.get("content-type", "").split(";", 1)[0].strip().lower()


async def read_body(request: Request, limit: int, too_large_message: str) -> bytes:
    """The raw body, in memory, refused as soon as it exceeds ``limit`` bytes."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise ApiError(413, "payload_too_large", too_large_message)
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise ApiError(413, "payload_too_large", too_large_message)
        chunks.append(chunk)
    return b"".join(chunks)


def make_every_answer(result: AnalysisResult) -> None:
    """The answers, the report and the text for the chat of an analysis, for nothing (UX-05): a loaded project replaces the
    analysis on the screen, so nothing may fail afterwards."""
    for contract in ("1", "2"):
        JSONResponse(result_json(result, contract))
    build_report_markdown(result)
    build_chat_context(result, document_readable=False)


def read_project(data: bytes) -> Project:
    """The project of a file (UX-05)."""
    try:
        return loads_project(data, try_out=make_every_answer)
    except ProjectRefused as exc:
        log.warning("project_refused code=%s step=%s", exc.code, exc.step)
        raise ApiError(400, exc.code, str(exc)) from None


def file_name(request: Request) -> str:
    """``X-Echo-Filename``, percent-encoded UTF-8 (encodeURIComponent), then cleaned."""
    raw = request.headers.get(FILENAME_HEADER, "").strip()
    if not raw:
        raise ApiError(400, "invalid_request", "Nom du fichier manquant : redéposez le PDF.")
    try:
        decoded = unquote(raw, encoding="utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ApiError(400, "invalid_request", "Nom du fichier illisible : renommez le PDF puis redéposez-le.") from exc
    return safe_name(decoded)


def company_headers(request: Request) -> tuple[str | None, str | None]:
    """``X-Echo-Siren`` and ``X-Echo-Naf`` (BEN-01), each optional; checked before anything starts."""
    from agents.naf_choice import typed_naf_code

    raw_siren = request.headers.get(SIREN_HEADER, "").strip()
    raw_naf = request.headers.get(NAF_HEADER, "").strip()
    try:
        siren = normalize_identifier(raw_siren) if raw_siren else None
    except InvalidIdentifier as exc:
        raise ApiError(400, "invalid_identifier", str(exc)) from None
    try:
        code_naf = typed_naf_code(raw_naf) if raw_naf else None
    except InvalidNafCode as exc:
        raise ApiError(400, "invalid_naf", str(exc)) from None
    return siren, code_naf


def cited_source(data: bytes) -> tuple[str | None, int, str, float | None]:
    """``{"document", "page", "label", "value"}`` of a source of the report (UX-04); ``document``, ``value`` optional."""
    try:
        body = json.loads(data.decode("utf-8"))
    except ValueError:   # UnicodeDecodeError and JSONDecodeError are two of them
        body = None
    if isinstance(body, dict) and set(body) <= {"document", "page", "label", "value"}:
        document, page, label, value = (body.get(key) for key in ("document", "page", "label", "value"))
        number = type(value) is int or (type(value) is float and math.isfinite(value))
        named = document is None or isinstance(document, str)
        if named and type(page) is int and isinstance(label, str) and 0 < len(label.strip()) <= MAX_LABEL_CHARS and (value is None or number):
            return document, page, label, value
    raise ApiError(400, "invalid_request", "Requête invalide : envoyez la page et le libellé de la source.")


async def guard(request: Request, call_next):
    """Local frontend only: Origin allow-list, ``X-Echo: 1`` on POST, no sniffing."""
    origin = request.headers.get("origin")
    if origin is not None and origin not in FRONTEND_ORIGINS:
        log.warning("origin_refused")
        response = error_response(403, "origin_refused", "Requête refusée : elle ne vient pas de l'écran Echo local.")
    elif request.method == "POST" and request.headers.get(ECHO_HEADER) != "1":
        response = error_response(403, "missing_header", "Requête refusée : en-tête X-Echo manquant.")
    else:
        response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


# --- app --------------------------------------------------------------------------------------


def create_app(llm_factory: Callable[[], LLMProvider] | None = None,
               chat_llm_factory: Callable[[], LLMProvider] | None = None,
               preload_rag: bool = False,
               voice_provider_factory: Callable[[], VoiceProvider] | None = None,
               company_lookup: CompanyLookup | None = None,
               sheet_reader: SheetReader | None = None,
               image_llm_factory: Callable[[], LLMProvider] | None = None) -> FastAPI:
    """``llm_factory`` builds the provider on the first analysis, ``chat_llm_factory`` the chat
    provider on the first question (tests inject fake ones). ``preload_rag`` starts loading
    the embeddings model when the server starts, without waiting for it.
    ``voice_provider_factory`` builds the voice provider of a call when ``VOICE_STUB`` is not
    ``1`` (CTR-04). By default each voice route builds its own real one (VOI-01, VOI-03), like
    ``sheet_reader`` with the real providers only: with an injected ``llm_factory``, 501.
    ``company_lookup`` (BEN-01): the SIREN / SIRET lookup with its cache (tests inject a fake transport).
    ``sheet_reader`` (INT-01): reads the balance sheet of the PDF before the agents. By default the real
    extraction with the real providers; none with an injected ``llm_factory``.
    ``image_llm_factory`` (REV-02): the model of the questions about an image, built on the first one."""

    def purge() -> None:
        """QUA-05: what is older than the retention is deleted, without waiting for a request."""
        session.purge()
        session.company_lookup.drop_expired(retention_seconds())
        purge_expired_files(retention_seconds())

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if preload_rag:
            preload_rag_in_background()
        watch = RetentionWatch(purge)
        watch.start()
        yield
        watch.stop()

    app = FastAPI(title="Echo API", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.preload_rag = preload_rag
    # The model roles (JAR-02) only with the real providers: an injected factory is used for every agent
    session = AnalysisSession(llm_factory or (lambda: build_default_llm()),
                              chat_llm_factory or (lambda: build_default_chat_llm()),
                              None if llm_factory is not None else (lambda: build_default_role_llms()),
                              company_lookup=company_lookup,
                              sheet_reader=sheet_reader or (read_balance_sheet if llm_factory is None else None))
    app.state.session = session

    # The last one added runs first: Host, then Origin / X-Echo, then CORS
    app.add_middleware(CORSMiddleware, allow_origins=FRONTEND_ORIGINS, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type", "X-Echo", "X-Echo-Filename", "X-Echo-Siren", "X-Echo-Naf"], allow_credentials=False)
    app.add_middleware(BaseHTTPMiddleware, dispatch=guard)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)

    @app.exception_handler(ApiError)
    async def on_api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.status, exc.code, exc.message)

    @app.exception_handler(Busy)
    async def on_busy(_request: Request, _exc: Busy) -> JSONResponse:
        return error_response(409, "analysis_running", "Une analyse est en cours : attendez qu'elle se termine.")

    @app.exception_handler(ChatBusy)
    async def on_chat_busy(_request: Request, _exc: ChatBusy) -> JSONResponse:
        return error_response(409, "chat_busy", "Une question est en cours : attendez la réponse d'Echo.")

    @app.exception_handler(NoAnalysis)
    async def on_no_analysis(_request: Request, _exc: NoAnalysis) -> JSONResponse:
        return error_response(409, "no_analysis", "Aucune analyse à discuter : lancez-en une ou chargez-en une.")

    @app.exception_handler(AnalysisFailed)
    async def on_analysis_failed(_request: Request, _exc: AnalysisFailed) -> JSONResponse:
        return error_response(409, "analysis_failed",
                              "L'analyse s'est arrêtée sur une erreur : relancez-la avant d'en discuter.")

    @app.exception_handler(RequestValidationError)
    async def on_invalid(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return error_response(400, "invalid_request", "Requête invalide.")

    @app.exception_handler(StarletteHTTPException)
    async def on_http(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "invalid_request")
        return error_response(exc.status_code, code, "Adresse inconnue." if exc.status_code == 404 else "Requête invalide.")

    @app.exception_handler(Exception)
    async def on_crash(_request: Request, exc: Exception) -> JSONResponse:
        log.error("api_crashed error=%s", type(exc).__name__)
        return error_response(500, "internal_error", GENERIC_ERROR_MESSAGE)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/privacy")
    def privacy() -> dict[str, Any]:
        from dotenv import load_dotenv

        load_dotenv(REPO_ROOT / ".env")   # LLM_PROVIDER may only be there; never over the environment
        return privacy_notice()

    @app.get("/api/analysis")
    def current(contract: Contract = "1") -> dict[str, Any]:
        return view_json(session, contract)

    @app.post("/api/analysis/document")
    async def document(request: Request) -> Response:
        """UX-04: the PDF of the analysis, to open at the page of a figure, with its line highlighted in a copy."""
        if _media_type(request) != "application/json":
            raise ApiError(415, "unsupported_media_type", 'Envoyez la source en JSON : {"page": 1, "label": "…"}.')
        name, page, label, value = cited_source(await read_body(request, MAX_SOURCE_BYTES, "Requête trop lourde : 4 Ko au plus."))
        if session.snapshot()["status"] == STATUS_RUNNING:
            raise Busy()
        pdf = session.pdf(name)
        if pdf is None:
            raise ApiError(409, "document_unavailable", f"Echo n'a plus ce PDF : ouvrez votre fichier à la page {page}.")
        try:
            opened = await run_in_threadpool(open_at, pdf, page, label, value)
        except ValueError as exc:
            raise ApiError(400, "invalid_request", str(exc)) from None
        log.info("document_page page=%d highlight=%s", page, opened.highlight)
        return Response(opened.pdf, media_type="application/pdf",
                        headers={"X-Echo-Highlight": opened.highlight, "X-Echo-View": opened.view})

    @app.post("/api/analysis", status_code=202)
    async def start(request: Request, contract: Contract = "1") -> dict[str, Any]:
        session.ensure_idle()   # analysis_running or chat_busy
        if _media_type(request) != "application/pdf":
            raise ApiError(415, "unsupported_media_type", "Envoyez un seul fichier PDF.")
        name = file_name(request)
        siren, code_naf = company_headers(request)
        limit_mb = MAX_DOCUMENT_BYTES // _MIB
        data = await read_body(request, MAX_DOCUMENT_BYTES,
                               f"Le fichier « {name} » dépasse {limit_mb} Mo : la limite est de {limit_mb} Mo.")
        if not data:
            raise ApiError(400, "document_refuse", f"Le fichier « {name} » est vide.")
        documents, problem = check_upload(name, data)
        if problem:
            raise ApiError(400, "document_refuse", problem)
        try:
            llm = session.get_llm()
        except Exception as exc:  # noqa: BLE001 - readable message, never the raw error
            log.warning("llm_setup_failed error=%s", type(exc).__name__)
            raise ApiError(503, "setup_error", setup_error_message(exc)) from None
        session.start(name, documents[name], llm, siren=siren, code_naf=code_naf)
        return view_json(session, contract)

    def show_saved(result: AnalysisResult, contract: Contract) -> dict[str, Any]:
        session.load(result, result.documents[0].name if result.documents else None)
        return view_json(session, contract)

    @app.get("/api/naf-2025")
    def naf_2025(code: str) -> dict[str, Any]:
        """BEN-06: what a code of the NAF 2025 is in the NAF rév. 2 of the sector ratios (table of the Insee, no call)."""
        from services.activity_codes import convert

        try:
            conversion = convert(validate_naf_code(code))
        except InvalidNafCode as exc:
            raise ApiError(400, "invalid_naf", str(exc)) from None
        if conversion is None:
            raise ApiError(404, "naf_not_found", "Ce code n'est pas dans la nomenclature NAF 2025.")
        return conversion.to_json()

    @app.post("/api/company")
    async def company(request: Request) -> dict[str, Any]:
        # The id travels in the body, never in the URL: access logs keep no SIREN (BEN-01).
        if _media_type(request) != "application/json":
            raise ApiError(415, "unsupported_media_type", 'Envoyez l\'identifiant en JSON : {"id": "…"}.')
        data = await read_body(request, MAX_COMPANY_BYTES, "Requête trop lourde : 1 Ko au plus.")
        try:
            body = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            body = None
        raw = body.get("id") if isinstance(body, dict) else None
        return await run_in_threadpool(lookup_company, raw if isinstance(raw, str) else "")

    def lookup_company(raw: str) -> dict[str, Any]:
        try:
            profile = session.company_lookup.lookup(raw)
        except InvalidIdentifier as exc:
            raise ApiError(400, "invalid_identifier", str(exc)) from None
        except CompanyLookupError as exc:
            if exc.code == "not_found":
                raise ApiError(404, "company_not_found", exc.message) from None
            raise ApiError(503, "company_lookup_unavailable", exc.message) from None
        return {"company": profile.to_json()}

    @app.get("/api/naf")
    def naf(code: str) -> dict[str, Any]:
        """BEN-02: the label of a NAF code and the closest activities, from the nomenclature only: nothing is called."""
        try:
            return describe_naf(code)
        except InvalidNafCode as exc:
            raise ApiError(400, "invalid_naf", str(exc)) from None
        except UnknownNafCode as exc:
            raise ApiError(404, "naf_not_found", str(exc)) from None

    @app.post("/api/analysis/example")
    def example(contract: Contract = "1") -> dict[str, Any]:
        session.ensure_idle()   # analysis_running or chat_busy
        try:
            result = loads_analysis(EXAMPLE_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            log.warning("example_unreadable error=%s", type(exc).__name__)
            raise ApiError(500, "internal_error", "Exemple fictif introuvable ou illisible.") from None
        return show_saved(result, contract)

    @app.post("/api/analysis/saved")
    async def saved(request: Request, contract: Contract = "1") -> dict[str, Any]:
        session.ensure_idle()   # analysis_running or chat_busy
        if _media_type(request) != "application/json":
            raise ApiError(415, "unsupported_media_type", "Envoyez le fichier JSON d'une analyse enregistrée.")
        data = await read_body(request, MAX_SAVED_BYTES, "Analyse enregistrée trop lourde : 2 Mo au plus.")
        try:
            result = loads_analysis(data.decode("utf-8"))
        except UnicodeDecodeError:
            raise ApiError(400, "invalid_saved",
                           "Analyse enregistrée illisible : le fichier n'est pas un texte UTF-8.") from None
        except ValueError as exc:
            message = str(exc)
            raise ApiError(400, "invalid_saved", message[:1].upper() + message[1:]) from None
        return show_saved(result, contract)

    def decide(decision, index: int, contract: Contract) -> dict[str, Any]:
        try:
            result = session.decide(decision, index)
        except ApprovalNotPendingError:
            raise ApiError(409, "not_pending", "Cette demande de validation n'est plus en attente.") from None
        except Busy:
            raise
        except Exception as exc:  # noqa: BLE001 - shown to the user, never crashes the screen
            log.warning("decision_failed error=%s", type(exc).__name__)
            raise ApiError(500, "decision_failed", DECISION_ERROR_MESSAGE) from None
        if result is None:
            raise ApiError(409, "no_analysis", "Aucune analyse à valider.")
        return view_json(session, contract)

    @app.post("/api/analysis/pending/{index}/approve")
    def approve_action(index: int, contract: Contract = "1") -> dict[str, Any]:
        return decide(approve, index, contract)

    @app.post("/api/analysis/pending/{index}/reject")
    def reject_action(index: int, contract: Contract = "1") -> dict[str, Any]:
        return decide(reject, index, contract)

    @app.get("/api/analysis/report")
    def report() -> Response:
        result = session.snapshot()["result"]
        if result is None or not report_available(result):
            raise ApiError(403, "approval_required", "Le rapport se télécharge une fois l'export approuvé.")
        return Response(build_report_markdown(result), media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{REPORT_FILE_NAME}"'})

    @app.get("/api/project/export")
    def export_project() -> Response:
        if session.running:
            raise Busy()
        snap = session.snapshot()
        result = snap["result"]
        if result is None:
            raise ApiError(409, "nothing_to_export", NOTHING_TO_EXPORT_MESSAGE)
        exchanges = session.exchanges(result)
        try:
            data = dumps_project(result, exchanges, snap.get("expires_at"), try_out=make_every_answer)
        except ValueError as exc:
            raise ApiError(409, "nothing_to_export", str(exc)) from None
        log.info("project_exported bytes=%d exchanges=%d balance_sheet=%s", len(data), len(exchanges),
                 result.balance_sheet is not None)
        return Response(data, media_type="application/json; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{PROJECT_FILE_NAME}"'})

    @app.post("/api/project/import")
    async def import_project(request: Request, contract: Contract = "1") -> dict[str, Any]:
        session.ensure_idle()   # analysis_running or chat_busy
        if _media_type(request) != "application/json":
            raise ApiError(415, "unsupported_media_type", "Envoyez le fichier JSON d'un projet Echo.")
        data = await read_body(request, MAX_PROJECT_BYTES, "Projet trop lourd : 2 Mo au plus.")
        project = await run_in_threadpool(read_project, data)
        documents = project.result.documents
        session.load(project.result, documents[0].name if documents else None, project.exchanges)
        log.info("project_loaded bytes=%d exchanges=%d", len(data), len(project.exchanges))
        return view_json(session, contract)

    @app.get("/api/analysis/saved-file")
    def saved_file() -> Response:
        result = session.snapshot()["result"]
        if result is None or result.error_code or result.incomplete:
            raise ApiError(409, "nothing_to_save", "Seule une analyse réussie peut être enregistrée.")
        return Response(dumps_analysis(result), media_type="application/json; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{SAVED_FILE_NAME}"'})

    @app.post("/api/simulate")
    async def simulate(request: Request) -> dict[str, Any]:
        """UX-09: the margins with other prices, quantities or costs. Arithmetic only: no model, nothing kept."""
        if _media_type(request) != "application/json":
            raise ApiError(415, "unsupported_media_type", 'Envoyez les changements en JSON : {"selling_price_pct": 3}.')
        data = await read_body(request, MAX_SIMULATION_BYTES, "Requête trop lourde : 1 Ko au plus.")
        try:
            levers = simulation.read_levers(json.loads(data.decode("utf-8")))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            raise ApiError(400, "invalid_request", "Requête illisible : envoyez les changements en JSON.") from None
        except ValueError as exc:
            raise ApiError(400, "invalid_request", str(exc)) from None
        if session.running:   # a chat question changes nothing here: only an analysis is waited for
            raise Busy()
        result = session.snapshot()["result"]
        if result is None:
            raise ApiError(409, "no_analysis", "Aucune analyse : lancez-en une pour simuler un changement.")
        log.info("simulation levers=%s", ",".join(name for name, value in levers.items() if value) or "-")
        if result.balance_sheet is None:
            message = simulation.RELOADED if is_saved(result) else simulation.NOT_READ
            raise ApiError(409, "simulation_unavailable", message)
        try:
            return simulation.simulate(result.balance_sheet, levers)
        except simulation.SimulationUnavailable as exc:
            raise ApiError(409, "simulation_unavailable", str(exc)) from None

    # --- chat about the finished analysis ----------------------------------------------------

    @app.get("/api/analysis/chat")
    def chat_state() -> dict[str, Any]:
        return {**session.chat_snapshot(), "max_chars": MAX_QUESTION_CHARS}

    def answer(question: str, spoken: bool, listener: ChatListener | None = None) -> dict[str, Any]:
        """Runs in a worker thread: one question, read-only, never resent. ``spoken`` is only
        used to choose the short variant of the prompt (VOI-04) and returned (CTR-04)."""
        result, documents = session.begin_chat()   # chat_busy, analysis_running, no_analysis, analysis_failed
        try:
            try:
                llm = session.get_chat_llm()
            except Exception as exc:  # noqa: BLE001 - readable message, never the raw error
                log.warning("chat_setup_failed error=%s", type(exc).__name__)
                raise ApiError(503, "setup_error", setup_error_message(exc)) from None
            if listener is not None:   # UX-08: the words are also given as they come
                llm = LiveLLM(llm, listener)
            try:
                reply = answer_question(question, result, llm, session.memory, documents, spoken=spoken)
            except Exception as exc:  # noqa: BLE001 - translated, never the raw provider text
                error = chat_provider_error(exc)
                log.warning("chat_failed error=%s code=%s", type(exc).__name__, error.code)
                raise error from None
            messages = session.memory.display()   # before end_chat: the deletion may come just after
        finally:
            session.end_chat()
        return {"answer": messages[-1], "messages": messages,
                "llm_calls": reply.llm_calls, "total_tokens": reply.total_tokens, "spoken": spoken}

    def event_error(exc: Exception) -> dict[str, Any]:
        """UX-08: a failure once the words have started. Same code and message as without streaming."""
        error = exc if isinstance(exc, ApiError) else ApiError(500, "internal_error", GENERIC_ERROR_MESSAGE)
        return {"code": error.code, "message": error.message}

    @app.post("/api/analysis/chat", response_model=None)
    async def ask(request: Request) -> dict[str, Any] | Response:
        if _media_type(request) != "application/json":
            raise ApiError(415, "unsupported_media_type", 'Envoyez la question en JSON : {"question": "…"}.')
        data = await read_body(request, MAX_CHAT_BYTES, "Message trop lourd : 8 Ko au plus.")
        try:
            body = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ApiError(400, "invalid_request", 'Requête illisible : envoyez {"question": "…"} en JSON.') from None
        if not isinstance(body, dict) or "question" not in body:
            raise ApiError(400, "invalid_request", 'Requête invalide : le champ « question » manque.')
        try:
            question = check_question(body["question"])
        except ValueError as exc:
            raise ApiError(400, "invalid_request", str(exc)) from None
        spoken = body.get("spoken", False)
        if not isinstance(spoken, bool):
            raise ApiError(400, "invalid_request", "Requête invalide : « spoken » doit valoir true ou false.")
        if wants_events(request):
            return await event_response(lambda listener: answer(question, spoken, listener), event_error)
        return await run_in_threadpool(answer, question, spoken)

    add_image_route(app, session, image_llm_factory or (lambda: build_default_image_llm()))

    @app.post("/api/analysis/chat/reset")
    def reset_chat() -> dict[str, Any]:
        session.reset_chat()
        return {"messages": []}

    add_voice_routes(app, voice_provider_factory, real_voice=llm_factory is None)
    return app


# --- question about an image (REV-02) ---------------------------------------------------------

MAX_IMAGE_REQUEST_BYTES = image_chat.MAX_IMAGE_CHARS + MAX_CHAT_BYTES   # an image and its question
IMAGE_REFUSED_MESSAGE = "Le modèle n'a pas pu lire cette image. Essayez avec une autre photo, plus nette ou moins grande."
IMAGE_REFUSED_STATUSES = frozenset({400, 413, 415, 422})


def image_provider_error(exc: Exception) -> ApiError:
    """The errors of the chat, and one more: the provider does not accept the image."""
    status = getattr(exc, "status_code", None) or getattr(exc, "status", None)   # Groq, Together
    if isinstance(exc, (groq.APIError, ProviderError)) and status in IMAGE_REFUSED_STATUSES:
        return ApiError(502, "image_refused", IMAGE_REFUSED_MESSAGE)
    return chat_provider_error(exc)


def add_image_route(app: FastAPI, session: AnalysisSession, llm_factory: Callable[[], LLMProvider]) -> None:
    """``POST /api/analysis/chat/image``: one question and its image. The rules are those of the chat (a finished
    analysis, one question at a time, never resent), but the model is another one, which does not know the analysis."""
    built: list[LLMProvider] = []   # once, on the first question; one question at a time, so no lock

    def answer(question: str, image: str) -> dict[str, Any]:
        session.begin_chat()   # chat_busy, analysis_running, no_analysis, analysis_failed
        try:
            try:
                if not built:
                    built.append(llm_factory())
            except Exception as exc:  # noqa: BLE001 - readable message, never the raw error
                log.warning("image_setup_failed error=%s", type(exc).__name__)
                raise ApiError(503, "setup_error", setup_error_message(exc)) from None
            try:
                reply = image_chat.answer_about_image(question, image, built[0], session.memory)
            except Exception as exc:  # noqa: BLE001 - translated, never the raw provider text
                error = image_provider_error(exc)
                log.warning("image_failed error=%s code=%s", type(exc).__name__, error.code)
                raise error from None
            messages = session.memory.display()
        finally:
            session.end_chat()
        return {"answer": messages[-1], "messages": messages,
                "llm_calls": reply.llm_calls, "total_tokens": reply.total_tokens}

    @app.post("/api/analysis/chat/image")
    async def ask_about_image(request: Request) -> dict[str, Any]:
        if _media_type(request) != "application/json":
            raise ApiError(415, "unsupported_media_type", 'Envoyez la question en JSON : {"question": "…", "image": "…"}.')
        data = await read_body(request, MAX_IMAGE_REQUEST_BYTES, "Image trop lourde : 4 Mo au plus une fois encodée.")
        try:
            body = json.loads(data.decode("utf-8"))
        except (ValueError, RecursionError):   # UnicodeDecodeError and JSONDecodeError are two ValueError
            body = None
        if not isinstance(body, dict):
            raise ApiError(400, "invalid_request", 'Requête illisible : envoyez {"question": "…", "image": "…"} en JSON.')
        try:
            question = check_question(body.get("question"))
        except ValueError as exc:
            raise ApiError(400, "invalid_request", str(exc)) from None
        try:
            image = image_chat.check_image(body.get("image"))
        except image_chat.ImageTooHeavy as exc:
            raise ApiError(413, "payload_too_large", str(exc)) from None
        except ValueError as exc:
            raise ApiError(400, "invalid_image", str(exc)) from None
        return await run_in_threadpool(answer, question, image)


# --- voice (CTR-04) ---------------------------------------------------------------------------


def add_voice_routes(app: FastAPI, voice_provider_factory: Callable[[], VoiceProvider] | None,
                     real_voice: bool = False) -> None:
    """``POST /api/voice/transcribe`` and ``POST /api/voice/speak``. Logs carry numbers and
    identifiers only: never the audio, the transcription, the text to speak or the base64.
    ``real_voice``: a route without injected provider uses its own real one, if it has one."""
    env_loaded = False

    def factory_of(real_factory: Callable[[], Any]) -> Callable[[], Any] | None:
        return voice_provider_factory or (real_factory if real_voice else None)

    def stub_enabled() -> bool:
        nonlocal env_loaded
        if not env_loaded:   # VOICE_STUB may live in the .env (never overrides the environment)
            from dotenv import load_dotenv

            load_dotenv(REPO_ROOT / ".env")
            env_loaded = True
        return voice_stub_enabled()

    def ensure_available(stub: bool, factory: Callable[[], Any] | None = voice_provider_factory) -> None:
        """501 before the body is read: without the stub nor a provider, never a fake answer."""
        if not stub and factory is None:
            raise ApiError(501, "not_implemented", VOICE_UNAVAILABLE_MESSAGE)

    def build_provider(stub: bool, factory: Callable[[], Any] | None = voice_provider_factory) -> VoiceProvider:
        if stub:
            return StubVoiceProvider()
        try:
            return factory()
        except Exception as exc:  # noqa: BLE001 - readable message, never the raw error
            log.warning("voice_setup_failed error=%s", type(exc).__name__)
            raise ApiError(503, "setup_error", setup_error_message(exc)) from None

    async def call_provider(function, *args):
        try:
            return await run_in_threadpool(function, *args)
        except Exception as exc:  # noqa: BLE001 - translated, never the raw provider text
            error = voice_provider_error(exc)
            log.warning("voice_failed error=%s status=%s code=%s", type(exc).__name__,
                        getattr(exc, "status", "-"), error.code)
            raise error from None

    def elapsed_ms(started: float) -> int:
        return round((time.perf_counter() - started) * 1000)

    def log_refused(event: str, exc: ApiError, stub: bool, started: float) -> None:
        """One line per refused call: our own status and code only, never a value of the client."""
        log.info("%s status=%d code=%s stub=%d total_ms=%d", event, exc.status, exc.code, stub, elapsed_ms(started))

    @app.post("/api/voice/transcribe")
    async def voice_transcribe(request: Request, language: str | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        stub = stub_enabled()
        try:
            return await transcribe_checked(request, language, stub, started)
        except ApiError as exc:
            log_refused("voice_transcribe", exc, stub, started)
            raise

    @app.post("/api/voice/speak")
    async def voice_speak(request: Request) -> dict[str, Any]:
        started = time.perf_counter()
        stub = stub_enabled()
        try:
            return await speak_checked(request, stub, started)
        except ApiError as exc:
            log_refused("voice_speak", exc, stub, started)
            raise

    def check_audio_length(duration_ms: int | None) -> None:
        if duration_ms is not None and duration_ms > MAX_AUDIO_MS:
            raise ApiError(422, "audio_too_long",
                           f"Enregistrement trop long : {MAX_AUDIO_MS // 1000} secondes au plus.")

    async def transcribe_checked(request: Request, language: str | None, stub: bool, started: float) -> dict[str, Any]:
        factory = factory_of(build_transcriber)
        ensure_available(stub, factory)
        mime_type = media_type(request.headers.get("content-type", ""))
        if not is_accepted_type(mime_type):
            raise ApiError(415, "unsupported_media_type",
                           "Format audio non pris en charge : WAV, WebM, Ogg ou MP4 uniquement.")
        if language is not None and language != LANGUAGE:
            raise ApiError(400, "invalid_request", f"Langue non prise en charge : seule « {LANGUAGE} » est acceptée.")
        limit_mb = MAX_AUDIO_BYTES // _MIB
        data = await read_body(request, MAX_AUDIO_BYTES, f"Enregistrement trop lourd : {limit_mb} Mo au plus.")
        if not data:
            raise ApiError(400, "invalid_request", "Enregistrement vide : parlez puis renvoyez-le.")
        if not matches_type(data, mime_type):
            raise ApiError(415, "unsupported_media_type", "Le contenu du fichier ne correspond pas au format annoncé.")
        measured_ms = None
        if mime_type == AUDIO_WAV:
            try:
                measured_ms = wav_duration_ms(data)
            except AudioFormatError:
                raise ApiError(415, "unsupported_media_type", "Fichier WAV illisible.") from None
            check_audio_length(measured_ms)
        provider = build_provider(stub, factory)
        transcript = await call_provider(provider.transcribe, data, mime_type, LANGUAGE)
        # WebM, Ogg and MP4 have no other measure; a WAV that is not plain PCM lies about its own
        if transcript.duration_ms is not None:
            check_audio_length(transcript.duration_ms - AUDIO_MS_MARGIN)
        duration_ms = transcript.duration_ms if transcript.duration_ms is not None else measured_ms
        log.info("voice_transcribe status=200 stub=%d mime=%s bytes=%d duration_ms=%s total_ms=%d",
                 stub, mime_type, len(data), duration_ms, elapsed_ms(started))
        return {"text": transcript.text, "language": transcript.language, "duration_ms": duration_ms, "stub": stub}

    async def speak_checked(request: Request, stub: bool, started: float) -> dict[str, Any]:
        factory = factory_of(build_speaker)
        ensure_available(stub, factory)
        if _media_type(request) != "application/json":
            raise ApiError(415, "unsupported_media_type", 'Envoyez le texte en JSON : {"text": "…"}.')
        data = await read_body(request, MAX_SPEAK_BYTES, f"Message trop lourd : {MAX_SPEAK_BYTES // 1024} Ko au plus.")
        try:
            body = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ApiError(400, "invalid_request", 'Requête illisible : envoyez {"text": "…"} en JSON.') from None
        if not isinstance(body, dict) or "text" not in body:
            raise ApiError(400, "invalid_request", "Requête invalide : le champ « text » manque.")
        try:
            text = check_speak_text(body["text"])
        except ValueError as exc:
            raise ApiError(400, "invalid_request", str(exc)) from None
        if not has_words(text):
            raise ApiError(400, "invalid_request", "Aucun texte à lire.")
        voice = body.get("voice", tts_voice())
        if voice != tts_voice():
            raise ApiError(400, "invalid_request", f"Voix non prise en charge : seule « {tts_voice()} » est disponible.")
        speech_format = body.get("format", DEFAULT_SPEECH_FORMAT)
        if not isinstance(speech_format, str) or speech_format not in SPEECH_FORMATS:
            raise ApiError(400, "invalid_request", "Format audio non pris en charge : seul « wav » est disponible.")
        provider = build_provider(stub, factory)
        speech = await call_provider(provider.speak, text, voice, speech_format)
        log.info("voice_speak status=200 stub=%d chars=%d bytes=%d duration_ms=%d total_ms=%d",
                 stub, len(text), len(speech.audio), speech.duration_ms, elapsed_ms(started))
        return {
            "audio": base64.b64encode(speech.audio).decode("ascii"),
            "format": speech.format,
            "mime_type": SPEECH_FORMATS[speech.format],
            "voice": speech.voice,
            "duration_ms": speech.duration_ms,
            "timings": [{"text": t.text, "start_ms": t.start_ms, "end_ms": t.end_ms} for t in speech.timings],
            "stub": stub,
        }


app = create_app(preload_rag=True)


if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    uvicorn.run(app, host=HOST, port=PORT)
