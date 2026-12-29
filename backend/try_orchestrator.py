"""Live end-to-end check of the orchestrator with the real Groq model (not a pytest test).

Usage, from the repo root:
    python backend/try_orchestrator.py                       # live analysis
    python backend/try_orchestrator.py --save analyse.json   # live analysis, saved if successful
    python backend/try_orchestrator.py --document data/bilan.pdf --save analyse.json
                                                              # live analysis of an uploaded PDF
    python backend/try_orchestrator.py --load analyse.json   # demo fallback: no key, no network

A live run needs GROQ_KEY in the repo .env. The model comes from config.LLM_MODEL,
the reasoning effort from config.LLM_REASONING_EFFORT. The specialists are the
active ones. Documents given with --document are read in memory, like an
upload, and readable by the specialists that have DOCUMENT_TOOLS (none of the
provisional ones yet: they use fictitious data).

Prints the full trace, the findings, the pending actions, calls, tokens per
agent, duration, HTTP 429 count and Groq rate-limit headers of every call.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from dotenv import load_dotenv
from services.output_file import json_file

REPO_ROOT = Path(__file__).resolve().parents[1]
REQUEST = (
    "Voici le bilan et le compte de résultat de mon entreprise (données fictives). "
    "Dis-moi ce qui va bien, ce qui va mal et quoi faire."
)
RATE_HEADERS = (
    "x-ratelimit-limit-requests",
    "x-ratelimit-remaining-requests",
    "x-ratelimit-limit-tokens",
    "x-ratelimit-remaining-tokens",
    "x-ratelimit-reset-tokens",
)


class RecordingClient:
    """Wraps a Groq client: same ``chat.completions.create``, plus per-call stats and headers."""

    def __init__(self, client) -> None:
        self._client = client
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        start = time.perf_counter()
        raw = self._client.chat.completions.with_raw_response.create(**kwargs)
        response = raw.parse()
        choice = response.choices[0]
        reasoning = getattr(choice.message, "reasoning", None) or ""
        self.calls.append({
            "duration_s": time.perf_counter() - start,
            "prompt_tokens": response.usage.prompt_tokens,
            "completion_tokens": response.usage.completion_tokens,
            "visible_chars": len(choice.message.content or ""),
            "reasoning_chars": len(reasoning),
            "think_in_content": "<think>" in (choice.message.content or ""),
            "finish_reason": choice.finish_reason,
            "tool_calls": len(choice.message.tool_calls or []),
            "headers": {name: raw.headers.get(name) for name in RATE_HEADERS},
        })
        return response


class RetryCounter(logging.Handler):
    """Counts the retries logged by the Groq SDK (429, 5xx, timeouts) and by the provider."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.sdk_retries = 0
        self.tool_use_failed = 0
        self.http_429 = 0

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if message.startswith("Retrying request"):
            self.sdk_retries += 1
        elif message.startswith("groq_tool_use_failed"):
            self.tool_use_failed += 1
        elif message.startswith("HTTP Request") and " 429 " in message:
            self.http_429 += 1


def summary_lines(result, duration_s: float, http_429: int) -> list[str]:
    """Calls, tokens (total and per agent), duration, HTTP 429 and findings of one analysis."""
    state = result.state
    usage = result.usage
    lines = [
        f"  Appels LLM          : {result.llm_calls}",
        f"  Tokens              : {usage.total_tokens} (prompt {usage.prompt_tokens}, "
        + f"completion {usage.completion_tokens})",
        "  Par agent           :",
    ]
    for name, usage in state.usage_by_agent.items():
        lines.append(f"    {name} : {state.calls_by_agent.get(name, 0)} appels, {usage.total_tokens} tokens")
    lines += [
        f"  Durée               : {duration_s:.1f} s",
        f"  Réponses HTTP 429    : {http_429}",
        f"  Constats            : {len(result.findings)}",
        f"  Actions en attente  : {sum(1 for p in result.pending if p.status == 'en attente')}",
    ]
    return lines


def print_result(result) -> None:
    print("\n=== Trace ===")
    for step in result.trace:
        print(f"  [{step.agent:<13}] {step.event:<11} {step.tool:<22} {step.arguments} ({step.duration_ms} ms)")

    print("\n=== Constats ===")
    for finding in result.findings:
        extra = " | ".join(x for x in (finding.chiffre, finding.formule) if x)
        print(f"  - [{finding.agent}/{finding.type}] {finding.texte}\n      source : {finding.source}"
              + (f"\n      {extra}" if extra else ""))

    print("\n=== Actions en attente ===")
    for index, action in enumerate(result.pending):
        print(f"  {index}. [{action.agent}] {action.tool.name} {action.arguments} -> {action.status}")

    print(f"\n=== Réponse (incomplète : {result.incomplete}, erreur : {result.error_code or 'aucune'}) ===")
    print(result.answer)


def print_report(result, client: RecordingClient, retries: RetryCounter, duration_s: float) -> None:
    print_result(result)

    print("\n=== Appels au modèle ===")
    for i, call in enumerate(client.calls, 1):
        print(f"  {i:>2}. {call['duration_s']:5.1f} s  prompt={call['prompt_tokens']:>5}  "
              f"completion={call['completion_tokens']:>5}  visible={call['visible_chars']:>5} car.  "
              f"raisonnement={call['reasoning_chars']:>5} car.  think_in_content={call['think_in_content']}  "
              f"finish={call['finish_reason']}  tool_calls={call['tool_calls']}  "
              f"tokens_restants={call['headers'].get('x-ratelimit-remaining-tokens')}")

    print("\n=== Bilan ===")
    print("\n".join(summary_lines(result, duration_s, retries.http_429)))
    biggest = max((c["prompt_tokens"] + c["completion_tokens"] for c in client.calls), default=0)
    print(f"  Plus gros appel     : {biggest} tokens")
    print(f"  Réessais SDK (429/5xx/timeout) : {retries.sdk_retries}")
    print(f"  Réessais tool_use_failed       : {retries.tool_use_failed}")


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Essai réel de l'orchestrateur Echo.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--save", metavar="FICHIER", help="enregistre l'analyse en JSON (.json) si elle a réussi")
    group.add_argument("--load", metavar="FICHIER", help="recharge une analyse enregistrée (ni clé ni réseau)")
    parser.add_argument("--document", metavar="PDF", action="append",
                        help="document à analyser, lu en mémoire comme un dépôt (option répétable)")
    args = parser.parse_args(argv)
    if args.save:
        try:
            json_file(args.save)
        except ValueError as exc:
            parser.error(str(exc))
    return args


def read_documents(paths: list[str]) -> dict[str, bytes]:
    """``{file name: bytes}`` of the given PDF paths. ValueError (readable) for a missing file."""
    documents: dict[str, bytes] = {}
    for raw in paths:
        path = Path(raw)
        if not path.is_file():
            raise ValueError(f"Document introuvable : {raw}")
        documents[path.name] = path.read_bytes()
    return documents


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # « » and € on a Windows console
    args = parse_args(argv)

    if args.load:
        from agents.project_file import loads_any

        result = loads_any(Path(args.load).read_bytes())
        print_result(result)
        print("\n=== Bilan (analyse enregistrée, aucun appel au modèle) ===")
        print("\n".join(summary_lines(result, 0.0, 0)))
        return 0

    try:
        documents = read_documents(args.document or [])
    except ValueError as exc:
        print(exc)
        return 2

    load_dotenv(REPO_ROOT / ".env")  # before importing config, so LLM_MODEL from .env is used
    if not os.getenv("GROQ_KEY"):
        print("GROQ_KEY absente du fichier .env : essai impossible.")
        return 2

    import config
    from agents.orchestrator import AGENT_TOOL_PREFIX, ORCHESTRATOR_NAME, run_analysis
    from providers.groq_provider import build_agent_llm, build_groq_client

    retries = RetryCounter()
    for name in ("groq._base_client", "providers.groq_provider", "httpx"):
        logger = logging.getLogger(name)
        logger.setLevel(logging.INFO)
        logger.addHandler(retries)

    client = RecordingClient(build_groq_client())
    llm = build_agent_llm(client)
    print(f"Modèle : {config.LLM_MODEL}  |  max_tokens : {llm.params.max_tokens}  |  "
          f"reasoning_effort : {llm.reasoning_effort or 'non envoyé'}")

    if documents:
        print("Documents : " + ", ".join(f"{name} ({len(data)} octets)" for name, data in documents.items()))

    start = time.perf_counter()
    result = run_analysis(REQUEST, llm, documents=documents or None)
    print_report(result, client, retries, time.perf_counter() - start)

    agents_called = {s.tool for s in result.trace
                     if s.agent == ORCHESTRATOR_NAME and s.tool.startswith(AGENT_TOOL_PREFIX) and s.event == "ok"}
    print(f"  Agents appelés avec succès     : {sorted(agents_called)}")

    if args.save:
        from agents.saved_analysis import save_analysis

        try:
            print(f"  Analyse enregistrée dans       : {save_analysis(result, args.save)}")
        except ValueError as exc:
            print(f"  Analyse non enregistrée        : {exc}")
    return 0 if len(agents_called) >= 2 else 1


if __name__ == "__main__":
    sys.exit(main())
