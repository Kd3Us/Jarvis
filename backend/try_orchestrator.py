"""Live end-to-end check of the orchestrator with the real Groq model (not a pytest test).

Usage, from the repo root:  python backend/try_orchestrator.py
Needs GROQ_KEY in the repo .env. The model comes from config.LLM_MODEL.
The specialists are the PROVISIONAL ones (fake tools, fictitious data).

Prints the full trace, the findings, the pending actions, tokens, calls,
duration, and Groq rate-limit information (headers of every call, SDK retries).
"""

from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from dotenv import load_dotenv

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


def print_report(result, client: RecordingClient, retries: RetryCounter, duration_s: float) -> None:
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

    print("\n=== Appels au modèle ===")
    for i, call in enumerate(client.calls, 1):
        print(f"  {i:>2}. {call['duration_s']:5.1f} s  prompt={call['prompt_tokens']:>5}  "
              f"completion={call['completion_tokens']:>5}  visible={call['visible_chars']:>5} car.  "
              f"raisonnement={call['reasoning_chars']:>5} car.  think_in_content={call['think_in_content']}  "
              f"finish={call['finish_reason']}  tool_calls={call['tool_calls']}")

    print("\n=== Bilan ===")
    print(f"  Appels LLM          : {result.llm_calls}")
    print(f"  Tokens              : {result.usage.total_tokens} "
          f"(prompt {result.usage.prompt_tokens}, completion {result.usage.completion_tokens})")
    print(f"  Plus gros appel     : {max((c['prompt_tokens'] + c['completion_tokens'] for c in client.calls), default=0)} tokens")
    print(f"  Durée               : {duration_s:.1f} s")
    print(f"  Réessais SDK (429/5xx/timeout) : {retries.sdk_retries}")
    print(f"  Réponses HTTP 429 (limite)     : {retries.http_429}")
    print(f"  Réessais tool_use_failed       : {retries.tool_use_failed}")
    if client.calls:
        print(f"  En-têtes Groq (dernier appel)  : {client.calls[-1]['headers']}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # « » and € on a Windows console
    load_dotenv(REPO_ROOT / ".env")  # before importing config, so LLM_MODEL from .env is used
    if not os.getenv("GROQ_KEY"):
        print("GROQ_KEY absente du fichier .env : essai impossible.")
        return 2

    import config
    from agents.orchestrator import AGENT_TOOL_PREFIX, ORCHESTRATOR_NAME, run_analysis
    from groq import Groq
    from providers.groq_provider import GroqLLMProvider

    retries = RetryCounter()
    for name in ("groq._base_client", "providers.groq_provider", "httpx"):
        logger = logging.getLogger(name)
        logger.setLevel(logging.INFO)
        logger.addHandler(retries)

    client = RecordingClient(Groq(api_key=os.environ["GROQ_KEY"]))
    llm = GroqLLMProvider(client, config.LLM_MODEL)
    print(f"Modèle : {config.LLM_MODEL}  |  max_tokens : {llm.params.max_tokens}")

    start = time.perf_counter()
    result = run_analysis(REQUEST, llm)
    print_report(result, client, retries, time.perf_counter() - start)

    agents_called = {s.tool for s in result.trace
                     if s.agent == ORCHESTRATOR_NAME and s.tool.startswith(AGENT_TOOL_PREFIX) and s.event == "ok"}
    print(f"  Agents appelés avec succès     : {sorted(agents_called)}")
    return 0 if len(agents_called) >= 2 else 1


if __name__ == "__main__":
    sys.exit(main())
