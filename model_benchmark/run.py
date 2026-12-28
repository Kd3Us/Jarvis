"""Measures the candidate models on the tasks of Echo (QUA-07). Read model_benchmark/README.md first.

    python -m model_benchmark.run --check                       # free: the names and the prices, against the catalog
    python -m model_benchmark.run --repeat 1 --max-usd 0.60     # paid: a first try
    python -m model_benchmark.run                               # paid: the real measures
    python -m model_benchmark.run --report model_benchmark/results/2026-12-28.json   # free: the table again

The calls are paid by the account of ``TOGETHER_API_KEY`` (.env). Only the fictitious demo data is sent. The results are
saved after each task: an interruption (Ctrl+C) only loses the task that is running.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any

import config
from providers import together_provider
from providers.factory import RoleLLMs, build_together_llm
from tools import rag

from model_benchmark import ROOT, measures, tasks

# The models of config.py, each one once, then the newer version of the first one, which Echo has never used
CANDIDATES = tuple(dict.fromkeys((config.TOGETHER_AGENTS_MODEL, config.TOGETHER_RESEARCH_MODEL, config.TOGETHER_FALLBACK_MODEL,
                                  "deepseek-ai/DeepSeek-V4.1-Flash-1214")))
CATALOG_URL = "https://api.together.ai/v1/models"
PRICES = ROOT / "model_benchmark" / "prices.json"
RESULTS = ROOT / "model_benchmark" / "results"


def read_prices() -> dict[str, dict[str, float]]:
    return json.loads(PRICES.read_text(encoding="utf-8"))["models"]


# --- the catalog (free) -----------------------------------------------------------------------------------


def read_catalog() -> Any:
    request = urllib.request.Request(CATALOG_URL, headers={"Authorization": f"Bearer {os.environ['TOGETHER_API_KEY']}",
                                                           "User-Agent": together_provider.USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def check(models: list[str], prices: dict[str, dict[str, float]], read_catalog: Callable[[], Any] = read_catalog) -> int:
    """0 when every name is in the catalog with the price of prices.json, else 1."""
    answer = read_catalog()
    listed = {item.get("id"): item for item in (answer.get("data", []) if isinstance(answer, dict) else answer)}
    problems = 0
    for model in models:
        ours = prices.get(model, {})
        written = f"{ours.get('input', '?')} / {ours.get('output', '?')}"
        if model not in listed:
            problems += 1
            print(f"{model}: NOT FOUND in the catalog of this account ({len(listed)} models)")
            continue
        theirs = listed[model].get("pricing") or {}
        now = f"{theirs.get('input', '?')} / {theirs.get('output', '?')}"
        same = all(math.isclose(float(theirs.get(way) or -1), ours.get(way, -2)) for way in ("input", "output"))   # 1 is 1.0
        problems += not same
        print(f"{model}: found, {now} in the catalog, {written} in prices.json{'' if same else '  <- to correct'}")
    return 1 if problems else 0


def check_search() -> int:
    """0 when the search of Echo can find the three answers: the question as it is, and as many excerpts as a model can
    ask for. Else 1. The search model runs on this computer: nothing is sent."""
    tool, missing = rag.get_rechercher_rag_tool(), 0
    for question, words in zip(tasks.SEARCH, tasks.IN_THE_EXCERPTS, strict=True):
        results = tool.execute({"requete": question.text, "nombre": rag.MAX_RESULTS})["resultats"]
        found = any(words in result["extrait"] for result in results)
        missing += not found
        print(f"search: {'the answer is in the excerpts' if found else 'NOT in the excerpts, change this question'}: {question.text}")
    return 1 if missing else 0


# --- the measures (paid) ---------------------------------------------------------------------------------------


@contextmanager
def only(model: str) -> Iterator[None]:
    """This model for every role, whatever the .env says, and no other one when it fails."""
    wanted = {config.MODEL_VARIABLES[role]: None for role in (config.ROLE_ORCHESTRATOR, config.ROLE_SYNTHESIS, config.ROLE_CHAT)}
    wanted |= {config.MODEL_VARIABLES[config.ROLE_AGENTS]: model, config.MODEL_VARIABLES[config.ROLE_RESEARCH]: model,
               config.MODEL_VARIABLES[config.ROLE_FALLBACK]: "", "LLM_PROVIDER": config.PROVIDER_TOGETHER}
    before = {name: os.environ.get(name) for name in wanted}
    _set(wanted)
    try:
        yield
    finally:
        _set(before)


def _set(values: dict[str, str | None]) -> None:
    for name, value in values.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


class Guard:
    """The way to the provider. A request is not sent when it could pass the limit, nor when the provider does not say
    what a call uses. The run stops when the account is refused: every later answer would count 0. A model that this
    account cannot use is left out for the same reason, and the others go on."""

    def __init__(self, max_usd: float, prices: dict[str, dict[str, float]]) -> None:
        self.max_usd, self.prices, self.model = max_usd, prices, ""
        self.spent = 0.0                        # by the finished tasks
        self.calls: list[measures.Call] = []    # of the task that is running

    def total(self) -> float:
        return self.spent + (measures.cost(self.calls, self.prices[self.model]) if self.model in self.prices else 0.0)

    def finish(self) -> list[measures.Call]:
        """The calls of the task that ends, once their cost is counted."""
        self.spent, calls, self.calls = self.total(), self.calls, []
        if any(not call["prompt_tokens"] for call in calls):
            raise measures.Stopped("the provider did not say how many tokens a call used: the cost is unknown")
        return calls

    def __call__(self, url: str, body: bytes, headers: dict[str, str],
                 timeouts: together_provider.StreamTimeouts) -> together_provider.HttpStream:
        if any(not call["prompt_tokens"] for call in self.calls):
            self.finish()
        price = self.prices[self.model]
        most = (len(body) * price["input"] + json.loads(body)["max_tokens"] * price["output"]) / 1e6   # a token: 1 byte or more
        if self.total() + most > self.max_usd:
            raise measures.Stopped(f"the next call could pass the limit of ${self.max_usd}")
        stream = together_provider.http_transport(url, body, headers, timeouts)
        if stream.status in (401, 402):
            stream.close()
            raise measures.Stopped(f"HTTP {stream.status}, the key is refused or there is no more credit")
        if stream.status in (403, 404):
            stream.close()
            raise measures.Refused(f"HTTP {stream.status}")
        return stream


def _write(output: Path, data: dict[str, Any]) -> None:
    """Written beside, then put in place: a failure never empties the file of what was already paid. The two halves of
    an emoji received in two pieces are joined: alone, a half cannot be written."""
    words = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    output.parent.mkdir(parents=True, exist_ok=True)
    draft = output.with_name(output.name + ".tmp")
    draft.write_text(words.encode("utf-16", "surrogatepass").decode("utf-16", "replace"), encoding="utf-8")
    draft.replace(output)


def measure(models: list[str], repeat: int, max_usd: float, output: Path,
            prices: dict[str, dict[str, float]]) -> list[measures.Entry]:
    """Every task for every model, ``repeat`` times. The order of the models turns, so that a slow moment of the
    provider is not always for the same one."""
    entries: list[measures.Entry] = []
    left_out: dict[str, str] = {}
    head = {"date": date.today().isoformat(), "models": models, "repeat": repeat, "max_usd": max_usd,
            "fallback": "none", "prices": prices, "left_out": left_out}
    guard = Guard(max_usd, prices)

    def save() -> None:
        _write(output, {**head, "spent_usd": round(guard.spent, 4), "entries": entries})

    save()   # before the first call: a file that cannot be written costs nothing
    try:
        for turn in range(repeat):
            shift = turn % len(models)
            for model in models[shift:] + models[:shift]:
                if model in left_out:
                    continue
                guard.model = model
                for name, task in tasks.TASKS.items():
                    if guard.spent >= max_usd:
                        raise measures.Stopped(f"the limit of ${max_usd} is reached")
                    try:
                        with only(model), measures.recorded_calls() as guard.calls:
                            start = time.perf_counter()
                            details = task(RoleLLMs(lambda role: build_together_llm(role, transport=guard)))
                            duration = time.perf_counter() - start
                    except measures.Refused as why:
                        if guard.calls or any(entry["model"] == model for entry in entries):   # it could use it before
                            raise measures.Stopped(f"{model} is now refused ({why})") from None
                        left_out[model] = str(why)
                        print(_left_out(model, str(why)))
                        save()
                        break
                    calls = guard.finish()
                    entries.append({"model": model, "task": name, "repeat": turn + 1, "score": details.pop("score"),
                                    "duration_s": round(duration, 2), "calls": calls, "details": details})
                    print(f"[{turn + 1}/{repeat}] {model} {name}: {_said(entries[-1])}, {duration:.0f} s, "
                          f"${guard.spent:.3f} in all")
                    save()
    except (measures.Stopped, KeyboardInterrupt) as why:   # the task that was cut is paid, but not kept
        guard.spent = guard.total()
        save()
        print(f"Stopped: {str(why) or 'interrupted'}. ${guard.spent:.2f} spent. What was measured before is kept.")
    if not entries:
        output.unlink()   # the same command can be run again
    return entries


def _left_out(model: str, why: str) -> str:
    return f"{model}: left out, the account cannot use it ({why})"


def _said(entry: measures.Entry) -> str:
    if entry["score"] is not None:
        return f"{entry['score'] * 100:.0f} / 100"
    details = entry["details"]
    state = "finished" if details["success"] else f"FAILED {details.get('error') or '(incomplete)'}"
    return f"{state}, reasoning {details['reasoning']['score'] * 100:.0f}, synthesis {details['synthesis']['score'] * 100:.0f}"


def print_report(entries: list[measures.Entry], prices: dict[str, dict[str, float]], models: list[str] | None = None,
                 repeat: int = 0, left_out: dict[str, str] | None = None) -> None:
    """``models`` and ``repeat``: what was asked. The rule only speaks when all of it was measured, except the models that
    the account cannot use (``left_out``)."""
    rows = measures.summary(entries, prices)
    print(f"\n{measures.table(rows)}\n")
    for model, why in (left_out or {}).items():
        print(_left_out(model, why))
    done = Counter((entry["model"], entry["task"]) for entry in entries)
    wanted = max([repeat, *done.values()], default=0)
    missing = [f"{model} {task} {done[model, task]}/{wanted}" for model in models or [row["model"] for row in rows]
               for task in tasks.TASKS if done[model, task] < wanted and model not in (left_out or {})]
    if missing or not entries:
        print(f"INCOMPLETE, so the rule gives nothing. Missing: {', '.join(missing) or 'everything'}.")
        return
    model, reason = measures.choose(rows)
    print(f"The rule gives: {f'`{model}`' if model else 'no model'}. {reason}")


def print_saved(file: Path) -> None:
    saved = json.loads(file.read_text(encoding="utf-8"))
    print_report(saved["entries"], saved["prices"], saved.get("models"), saved.get("repeat", 0), saved.get("left_out"))


# --- command line -------------------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m model_benchmark.run", description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="names, prices and search of Echo (free), then stop")
    parser.add_argument("--report", type=Path, metavar="FILE", help="write the table of a saved run (free), then stop")
    parser.add_argument("--models", nargs="+", default=list(CANDIDATES))
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--max-usd", type=float, default=2.5, help="no call that could pass it is sent (default: 2.5)")
    parser.add_argument("--output", type=Path, default=RESULTS / f"{date.today().isoformat()}.json")
    options = parser.parse_args(argv)
    if options.report:
        print_saved(options.report)
        return 0
    prices = read_prices()
    unknown = [model for model in options.models if not {"input", "output"} <= set(prices.get(model, {}))]
    if unknown:
        parser.error(f"no price in prices.json for {', '.join(unknown)}: the limit of the cost could not be kept")
    os.environ["LLM_PROVIDER"] = config.PROVIDER_TOGETHER
    config.check_api_keys()
    if options.check:
        return max(check(options.models, prices), check_search())
    if options.output.exists():
        parser.error(f"{options.output} exists: choose another name with --output")
    print("Loading the search model, so that the first model is not slowed down by it...")
    rag.get_rechercher_rag_tool().execute({"requete": "remise"})
    if not measure(options.models, options.repeat, options.max_usd, options.output, prices):
        return 1
    print_saved(options.output)
    print(f"\nEvery answer is in {options.output}: read them before you decide.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
