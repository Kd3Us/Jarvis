"""What the analysis screen shows, as pure functions (tested without Streamlit).

``app.py`` only lays these out. Nothing here calls the model by itself or writes a file.
Text coming from the model, the PDF or a saved file is untrusted: pass it through
``escape_markdown`` before any Streamlit element that renders Markdown.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections.abc import Callable

from agents.documents import DocumentError, load_document
from agents.findings import Finding, is_fictitious
from agents.journal import api_error_code, attempts
from agents.loop import EVENT_BLOCKED, EVENT_ERROR, STATUS_APPROVED
from agents.orchestrator import (
    INDICATOR_PROMPT_KEY,
    ORCHESTRATOR_NAME,
    AnalysisResult,
    load_orchestrator_prompt,
)
from agents.readable_text import readable_text
from agents.saved_analysis import SAVED_NOTICE
from agents.specialists import ACTIVE_SPECIALISTS
from providers.base import LLMProvider
from services.error_translator import ErrorCode

log = logging.getLogger(__name__)

EXPORT_TOOL_NAME = "exporter_rapport"
FICTITIOUS_LABEL = "FICTIVES (démo)"
UPLOADED_LABEL = "déposées"
UNKNOWN_AGENT = "non identifié"
FINDING_GROUPS: tuple[tuple[str, str], ...] = (("bon", "Bon"), ("mauvais", "Mauvais"), ("action", "À faire"))
_ARGUMENTS_CHARS = 300
_SAVED_PREFIX = f"> **{SAVED_NOTICE}**"

# ASCII punctuation with a Markdown meaning (links, images, HTML, autolinks, emphasis,
# headings, lists, tables, Streamlit colors and icons, LaTeX). « , ; ? % ' " » stay as is.
_MARKDOWN_CHARS = re.compile(r"([!#$&()*+\-./:<=>@\[\\\]^_`{|}~])")

RATE_LIMIT_MESSAGE = (
    "Quota Groq atteint (offre gratuite : 8 000 tokens par minute, 1 000 requêtes par jour). "
    "L'analyse n'est pas relancée automatiquement : attendez une minute avant de la relancer vous-même. "
    "Si le quota du jour est épuisé, réessayez demain ou rechargez une analyse enregistrée."
)
AUTH_MESSAGE = "Clé Groq invalide ou refusée : vérifiez GROQ_KEY dans le fichier .env, puis relancez l'écran."
MISSING_KEY_MESSAGE = (
    "Clé Groq absente : ajoutez GROQ_KEY dans le fichier .env (voir .env.example), puis relancez l'écran."
)
# Together (JAR-02): no free quota per minute; a 429 means high demand on the model
TOGETHER_RATE_LIMIT_MESSAGE = (
    "Together limite temporairement les requêtes (forte demande sur le modèle). "
    "L'analyse n'est pas relancée automatiquement : attendez un instant avant de la relancer vous-même."
)
TOGETHER_AUTH_MESSAGE = (
    "Clé Together invalide ou refusée : vérifiez TOGETHER_API_KEY dans le fichier .env, puis relancez l'écran."
)
TOGETHER_MISSING_KEY_MESSAGE = (
    "Clé Together absente : ajoutez TOGETHER_API_KEY dans le fichier .env (voir .env.example), "
    "puis relancez l'écran."
)
SETUP_MESSAGE = "Impossible de préparer le modèle : vérifiez le fichier .env, puis relancez l'écran."
GENERIC_ERROR_MESSAGE = "Une erreur inattendue est survenue. Rechargez la page ; rien n'a été relancé."

__all__ = [
    "FINDING_GROUPS",
    "UNKNOWN_AGENT",
    "ProgressLLM",
    "answer_text",
    "auth_message",
    "check_upload",
    "error_message",
    "escape_markdown",
    "fictitious_notice",
    "file_identity",
    "grouped_findings",
    "is_saved",
    "pending_rows",
    "progress_label",
    "rate_limit_message",
    "report_available",
    "setup_error_message",
    "trace_journal",
    "trace_problems",
    "trace_rows",
]


# --- untrusted text ---------------------------------------------------------------------------


def escape_markdown(text: str) -> str:
    """``text`` shown literally by Markdown: no link, image, autolink, HTML or formatting.

    A backslash goes before every Markdown punctuation character (CommonMark
    escape); line breaks are kept as hard breaks.
    """
    escaped = _MARKDOWN_CHARS.sub(r"\\\1", str(text))
    return escaped.replace("\r\n", "\n").replace("\n", "  \n")


# --- findings ---------------------------------------------------------------------------------


def _is_fictitious_finding(result: AnalysisResult, finding: Finding) -> bool:
    return is_fictitious(finding) or finding.agent in result.fictitious_agents


def _finding_row(result: AnalysisResult, finding: Finding) -> dict:
    """``Chiffre`` is made readable here only: the recorded figure stays as it was written (INT-01)."""
    return {
        "Constat": finding.texte,
        "Chiffre": readable_text(finding.chiffre),
        "Formule": finding.formule,
        "Source": finding.source,
        "Agent": finding.agent,
        "Données": FICTITIOUS_LABEL if _is_fictitious_finding(result, finding) else UPLOADED_LABEL,
    }


def grouped_findings(result: AnalysisResult) -> list[tuple[str, list[dict]]]:
    """Findings in three groups, always in this order: Bon, Mauvais, À faire."""
    return [
        (title, [_finding_row(result, f) for f in result.findings if f.type == finding_type])
        for finding_type, title in FINDING_GROUPS
    ]


def fictitious_notice(result: AnalysisResult) -> str | None:
    if not result.fictitious_agents:
        return None
    agents = ", ".join(result.fictitious_agents)
    return (f"Données FICTIVES (démo) : les constats des agents {agents} ne portent pas sur "
            "l'entreprise analysée. Ils montrent seulement le fonctionnement de ces agents, "
            "en attendant leurs vraies données.")


# --- answer and saved analysis ----------------------------------------------------------------


def is_saved(result: AnalysisResult) -> bool:
    """The notice is added by ``loads_analysis``: it cannot be removed by editing the file."""
    return result.answer.startswith(_SAVED_PREFIX)


def answer_text(result: AnalysisResult) -> str:
    """The answer without the « Analyse enregistrée » notice (the screen shows a banner instead)."""
    if not is_saved(result):
        return result.answer
    return result.answer.split("\n\n", 1)[1] if "\n\n" in result.answer else ""


# --- trace and human validation ---------------------------------------------------------------


def _arguments(arguments: dict) -> str:
    text = json.dumps(arguments, ensure_ascii=False, default=str)
    return text if len(text) <= _ARGUMENTS_CHARS else text[: _ARGUMENTS_CHARS - 1] + "…"


def trace_rows(result: AnalysisResult) -> list[dict]:
    """One numbered row per step, in the order of the trace (end of each call)."""
    return [
        {"N°": number, "Agent": s.agent, "Événement": s.event, "Outil": s.tool,
         "Arguments": _arguments(s.arguments), "Durée (ms)": s.duration_ms}
        for number, s in enumerate(result.trace, start=1)
    ]


def trace_journal(result: AnalysisResult) -> list[dict]:
    """QUA-01, one entry per step of the trace: ``attempt`` and ``error_code`` (None without error)."""
    return [{"attempt": attempt, "error_code": api_error_code(s)}
            for s, attempt in zip(result.trace, attempts(result.trace), strict=True)]


def trace_problems(result: AnalysisResult) -> list[str]:
    """The failed or blocked steps (the trace keeps the event, not the error text)."""
    return [
        f"Étape {number} : agent {s.agent}, outil {s.tool} : {s.event}"
        for number, s in enumerate(result.trace, start=1)
        if s.event in (EVENT_ERROR, EVENT_BLOCKED)
    ]


def pending_rows(result: AnalysisResult) -> list[dict]:
    """« N° » is the index to give to ``approve`` / ``reject``."""
    return [
        {"N°": index, "Agent": p.agent, "Outil": p.tool.name, "Arguments": _arguments(p.arguments),
         "Statut": p.status}
        for index, p in enumerate(result.pending)
    ]


def report_available(result: AnalysisResult) -> bool:
    """The Markdown report is offered only once the user approved the export."""
    return any(p.tool.name == EXPORT_TOOL_NAME and p.status == STATUS_APPROVED for p in result.pending)


# --- readable errors --------------------------------------------------------------------------


def error_message(result: AnalysisResult) -> str | None:
    """The message to show as an error, or None. Never a raw provider error."""
    if not result.error_code:
        return None
    if result.error_code == ErrorCode.RATE_LIMIT.value:
        return rate_limit_message()
    if result.error_code == ErrorCode.AUTH_INVALID.value:
        return auth_message()
    # DOCUMENT_REFUSE and the other codes: the answer is already the readable message
    return result.answer or GENERIC_ERROR_MESSAGE


def _together_active() -> bool:
    """True when the active provider is Together (an invalid LLM_PROVIDER counts as the default)."""
    import config

    try:
        return config.provider() == config.PROVIDER_TOGETHER
    except ValueError:
        return config.DEFAULT_PROVIDER == config.PROVIDER_TOGETHER


def rate_limit_message() -> str:
    return TOGETHER_RATE_LIMIT_MESSAGE if _together_active() else RATE_LIMIT_MESSAGE


def auth_message() -> str:
    return TOGETHER_AUTH_MESSAGE if _together_active() else AUTH_MESSAGE


def setup_error_message(exc: Exception) -> str:
    """Message for a failure while building the model; never the raw text of an unknown error."""
    if isinstance(exc, ValueError) and "TOGETHER_API_KEY" in str(exc):
        return TOGETHER_MISSING_KEY_MESSAGE
    if isinstance(exc, ValueError) and "GROQ_KEY" in str(exc):
        return MISSING_KEY_MESSAGE
    return SETUP_MESSAGE


# --- uploaded PDF -----------------------------------------------------------------------------


def check_upload(name: str, data: bytes) -> tuple[dict[str, bytes] | None, str | None]:
    """Check one uploaded PDF at once: ``({name: bytes}, None)`` or ``(None, readable reason)``."""
    try:
        load_document(name, data)
    except DocumentError as exc:
        return None, str(exc)
    return {name: data}, None


def file_identity(name: str, data: bytes) -> str:
    """Same file = same name and same content."""
    return hashlib.sha256(name.encode("utf-8") + b"\0" + data).hexdigest()


# --- progress ---------------------------------------------------------------------------------


def progress_label(agent: str, call_number: int) -> str:
    return f"Appel n°{call_number} au modèle : agent {agent}"


class ProgressLLM(LLMProvider):
    """Wraps the provider to report which agent calls the model, without changing anything.

    Arguments, responses and exceptions go through untouched. The agent is
    recognised by its system prompt; an unknown one gets ``UNKNOWN_AGENT``. A
    failing ``on_progress`` is logged and ignored: it never breaks the analysis.

    JAR-02: ``wrap(other)`` wraps the provider of another model role with the same
    callback and the same call counter (one numbering for the whole analysis). The
    settings of the wrapped provider (``params``, ``final_max_tokens``,
    ``request_token_limit``...) are read through the wrapper.

    INT-01: ``wrap(other, agent=...)`` names the agent instead of recognising it (the extraction of
    the balance sheet is not a specialist). The prompt a specialist gets with a normalized balance
    sheet (``prompt_avec_bilan``) is recognised like its usual one.

    ``on_tools`` (optional): called once the model answered, with the call number and
    the names of the tools it asked for, kept only if they were offered to that call
    (a name made up by the model is dropped). Read only, like ``on_progress``: nothing
    is called if the model raises, and a failing ``on_tools`` is logged and ignored.
    """

    def __init__(self, llm: LLMProvider, on_progress: Callable[[str, int], None],
                 specialists: list[dict] | None = None, _shared: ProgressLLM | None = None,
                 on_tools: Callable[[int, list[str]], None] | None = None, _agent: str | None = None) -> None:
        self.llm = llm
        self.on_progress = on_progress
        self._agent = _agent
        self._counter = _shared._counter if _shared is not None else [0]
        if _shared is not None:
            self.on_tools = _shared.on_tools
            self._agents = _shared._agents
            return
        self.on_tools = on_tools
        specs = ACTIVE_SPECIALISTS if specialists is None else specialists
        self._agents = {spec[prompt]: spec["name"] for spec in specs
                        for prompt in ("system_prompt", INDICATOR_PROMPT_KEY) if prompt in spec}
        try:
            self._agents[load_orchestrator_prompt()] = ORCHESTRATOR_NAME
        except OSError:
            log.warning("progress_orchestrator_prompt_unreadable")

    @property
    def calls(self) -> int:
        return self._counter[0]

    def wrap(self, llm: LLMProvider, agent: str | None = None) -> ProgressLLM:
        """The same progress report around ``llm`` (provider of another model role). ``agent``: the
        name reported for all its calls."""
        return ProgressLLM(llm, self.on_progress, _shared=self, _agent=agent)

    def __getattr__(self, name: str):
        # Only called for attributes the wrapper does not have: the wrapped provider's settings
        llm = self.__dict__.get("llm")
        if llm is None or name.startswith("_"):
            raise AttributeError(name)
        return getattr(llm, name)

    def complete(self, messages, params=None, tools=None):
        self._counter[0] += 1
        number = self.calls
        self._notify(messages)
        response = self.llm.complete(messages, params=params, tools=tools)
        self._notify_tools(number, response, tools)
        return response

    def stream(self, messages, params=None):
        return self.llm.stream(messages, params=params)

    def _agent_of(self, messages) -> str:
        if self._agent is not None:
            return self._agent
        first = messages[0] if messages else None
        if not isinstance(first, dict) or first.get("role") != "system":
            return UNKNOWN_AGENT
        content = first.get("content")
        return self._agents.get(content, UNKNOWN_AGENT) if isinstance(content, str) else UNKNOWN_AGENT

    def _notify(self, messages) -> None:
        try:
            self.on_progress(self._agent_of(messages), self.calls)
        except Exception as exc:  # noqa: BLE001 - the display never breaks the analysis
            log.warning("progress_display_failed error=%s", type(exc).__name__)

    def _notify_tools(self, number: int, response, tools) -> None:
        if self.on_tools is None:
            return
        try:
            offered = set(_offered_tool_names(tools))
            requested = [call.name for call in getattr(response, "tool_calls", None) or []]
            self.on_tools(number, [name for name in requested if name in offered])
        except Exception as exc:  # noqa: BLE001 - the display never breaks the analysis
            log.warning("progress_tools_display_failed error=%s", type(exc).__name__)


def _offered_tool_names(tools) -> list[str]:
    """Names of the tool schemas offered to a call (``{"type": "function", "function": {...}}``)."""
    names = []
    for tool in tools or []:
        if not isinstance(tool, dict):
            continue
        schema = tool.get("function", tool)
        name = schema.get("name") if isinstance(schema, dict) else None
        if isinstance(name, str):
            names.append(name)
    return names
