"""What is measured, how it is summed up, and the rule of the choice (QUA-07)."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from statistics import mean, median
from typing import Any

PROVIDER_LOG = "providers.together_provider"
CALL_LINE = re.compile(r"^llm_call .*\bttft_ms=(?P<ttft_ms>\d+|-) total_ms=(?P<total_ms>\d+) "
                       r"prompt_tokens=(?P<prompt_tokens>\d+) completion_tokens=(?P<completion_tokens>\d+)")

# « Intensive chat »: a director who asks a lot. An assumption, not a measure of real use.
QUESTIONS_PER_DAY, DAYS_PER_MONTH = 50, 22

# The rule of the choice, written before the first measure (docs/decisions/D50-model-benchmark.md)
LOWEST_SCORE = 0.6      # under it on one task, the model is not used
AS_GOOD = 0.05          # at most five points under the best quality
SAME_PRICE = 1.10       # at most 10 % dearer than the cheapest

CHAT_TASKS = ("search", "conversation")
SCORES = ("extraction", "reasoning", "synthesis", "search", "conversation")

Call = dict[str, int | None]
Entry = dict[str, Any]
Price = dict[str, float]


# --- the calls --------------------------------------------------------------------------------------------


class Stopped(BaseException):
    """The run ends here. Not an ``Exception``: the agents and the tasks catch those, and would go on asking."""


class Refused(BaseException):
    """The account cannot use the model that is measured. Not an ``Exception``, for the same reason."""


class _Recorder(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.calls: list[Call] = []

    def emit(self, record: logging.LogRecord) -> None:
        found = CALL_LINE.match(record.getMessage())
        if found:
            self.calls.append({name: None if value == "-" else int(value) for name, value in found.groupdict().items()})
        elif record.levelno >= logging.WARNING:   # a retry or a failure: numbers and labels only (D18)
            print(f"    {record.getMessage()}")


@contextmanager
def recorded_calls() -> Iterator[list[Call]]:
    """The successful calls made meanwhile, read in the line that the provider logs for each one (D18)."""
    log, recorder = logging.getLogger(PROVIDER_LOG), _Recorder()
    level = log.level
    log.addHandler(recorder)
    log.setLevel(logging.INFO)
    try:
        yield recorder.calls
    finally:
        log.removeHandler(recorder)
        log.setLevel(level)


def cost(calls: list[Call], price: Price) -> float:
    """In dollars, at the full price: the tokens kept in cache by the provider cost less, so this is a maximum."""
    return sum((call["prompt_tokens"] or 0) * price["input"] + (call["completion_tokens"] or 0) * price["output"]
               for call in calls) / 1e6


# --- the summary ----------------------------------------------------------------------------------------------


def _speed(call: Call) -> float | None:
    """Tokens per second once the answer has started."""
    writing = (call["total_ms"] or 0) - (call["ttft_ms"] or 0)
    return (call["completion_tokens"] or 0) * 1000 / writing if writing > 0 and call["ttft_ms"] is not None else None


def _middle(values: list[float | None]) -> float | None:
    known = [value for value in values if value is not None]
    return median(known) if known else None


def _average(values: list[float | None]) -> float | None:
    known = [value for value in values if value is not None]
    return mean(known) if known else None


def summary(entries: list[Entry], prices: dict[str, Price]) -> list[dict[str, Any]]:
    """One row per model, in the order they were measured."""
    return [_row(model, [e for e in entries if e["model"] == model], prices.get(model))
            for model in dict.fromkeys(entry["model"] for entry in entries)]


def _row(model: str, entries: list[Entry], price: Price | None) -> dict[str, Any]:
    of = {task: [e for e in entries if e["task"] == task] for task in ("extraction", "workflow", *CHAT_TASKS)}
    scores: dict[str, float | None] = {
        **{task: _average([e["score"] for e in of[task]]) for task in ("extraction", *CHAT_TASKS)},
        **{part: _average([e["details"][part]["score"] for e in of["workflow"]]) for part in ("reasoning", "synthesis")}}
    known = [score for score in scores.values() if score is not None]
    analyses = [[e for e in entries if e["repeat"] == r and e["task"] in ("extraction", "workflow")]
                for r in dict.fromkeys(e["repeat"] for e in entries)]
    analyses = [parts for parts in analyses if len(parts) == 2]   # a run stopped in the middle: not a whole analysis
    unread = {e["repeat"] for e in of["extraction"] if e["details"].get("error")}   # the balance sheet was not read
    chat = [e for task in CHAT_TASKS for e in of[task]]
    questions = sum(e["details"].get("questions", 0) for e in chat)
    chat_calls = [call for e in chat for call in e["calls"]]
    question_usd = cost(chat_calls, price) / questions if price and questions else None
    return {
        "model": model,
        "scores": {name: scores[name] for name in SCORES if scores[name] is not None},
        "quality": mean(known) if known else None,
        "succeeded": sum(bool(e["details"].get("success")) and e["repeat"] not in unread for e in of["workflow"]),
        "analyses": len(of["workflow"]),
        "analysis_s": _middle([sum(e["duration_s"] for e in parts) for parts in analyses]),
        "answer_s": sum(e["duration_s"] for e in chat) / questions if questions else None,
        "first_word_s": _middle([None if c["ttft_ms"] is None else c["ttft_ms"] / 1000 for c in chat_calls]),
        "tokens_per_s": _middle([_speed(call) for e in entries for call in e["calls"]]),
        "analysis_usd": _average([cost([c for e in parts for c in e["calls"]], price) for parts in analyses]) if price else None,
        "question_usd": question_usd,
        "month_usd": None if question_usd is None else question_usd * QUESTIONS_PER_DAY * DAYS_PER_MONTH,
    }


def table(rows: list[dict[str, Any]]) -> str:
    """The Markdown table of the page: one column per model."""
    def line(title: str, write) -> str:
        cells = []
        for row in rows:
            try:
                cells.append(write(row))
            except (KeyError, TypeError):   # not measured, or no price
                cells.append("?")
        return f"| {title} | " + " | ".join(cells) + " |"

    def points(value: float) -> str:
        return f"{value * 100:.0f}"

    lines = [
        "| | " + " | ".join(f"`{row['model']}`" for row in rows) + " |",
        "|---|" + "---|" * len(rows),
        line("**Quality** (average of the five scores, on 100)", lambda r: f"**{points(r['quality'])}**"),
        *(line(name.capitalize(), lambda r, name=name: points(r["scores"][name])) for name in SCORES),
        line("Analyses that succeed", lambda r: f"{r['succeeded']} / {r['analyses']}"),
        line("Time of an analysis", lambda r: f"{r['analysis_s']:.0f} s"),
        line("Time of a chat answer", lambda r: f"{r['answer_s']:.1f} s"),
        line("First piece of a call, in the chat", lambda r: f"{r['first_word_s']:.1f} s"),
        line("Speed once started", lambda r: f"{r['tokens_per_s']:.0f} tokens/s"),
        line("Cost of an analysis", lambda r: f"${r['analysis_usd']:.3f}"),
        line("Cost of a question", lambda r: f"${r['question_usd']:.4f}"),
        line(f"Intensive chat, a month ({QUESTIONS_PER_DAY} questions a day, {DAYS_PER_MONTH} days)",
             lambda r: f"${r['month_usd']:.2f}"),
    ]
    return "\n".join(lines)


# --- the choice ----------------------------------------------------------------------------------------------------


def choose(rows: list[dict[str, Any]]) -> tuple[str | None, str]:
    """The model given by the rule, and why. It is a proposal: a person reads the answers and decides."""
    fit = [r for r in rows if r["analyses"] and r["succeeded"] == r["analyses"] and set(r["scores"]) == set(SCORES)
           and min(r["scores"].values()) >= LOWEST_SCORE and r["analysis_usd"] is not None]
    if not fit:
        return None, (f"No model has every analysis finished, {LOWEST_SCORE * 100:.0f} points or more at every task and "
                      "a known price.")
    best = max(r["quality"] for r in fit)
    good = [r for r in fit if r["quality"] >= best - AS_GOOD]
    cheapest = min(r["analysis_usd"] for r in good)
    chosen = min((r for r in good if r["analysis_usd"] <= cheapest * SAME_PRICE), key=lambda r: r["analysis_s"])
    return chosen["model"], (
        f"{len(fit)} of {len(rows)} models finish every analysis with {LOWEST_SCORE * 100:.0f} points or more at every "
        f"task. {len(good)} of them are within {AS_GOOD * 100:.0f} points of the best quality ({best * 100:.0f}). "
        f"Among these, this one costs ${chosen['analysis_usd']:.3f} per analysis (the cheapest: ${cheapest:.3f}) and "
        f"takes {chosen['analysis_s']:.0f} s.")
