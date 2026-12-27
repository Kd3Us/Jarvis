"""Test helpers for DAT-01 (balance sheet extraction). Like fakes.py, not a test file.

- ``table_line``: one aligned table row for ``pdf_samples.make_text_pdf`` (pypdf's layout mode
  keeps the spaces, so an empty cell stays under its own column).
- ``MappingLLM``: a fake model that answers like the real one should: it reads the
  ``<document>`` block of the user message (lines ``<id> | p<page> | <text>``, ids ``L12`` for
  table rows, ``T3`` for text lines) and maps fields to line ids by label. ``"@label"`` is
  replaced by the id of the line with that label; a callable gets the (id, page, text) lines and
  returns the value; any other value is sent as is (to script wrong answers: a number, an
  unknown id...).
- ``demo_fields``: label of every field in data/bilan.pdf, read from the demo fixture (DAT-11).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from fakes import FakeLLMProvider
from providers.base import LLMResponse, Usage

FIXTURES = Path(__file__).resolve().parent / "fixtures"
LABEL_WIDTH, CELL_WIDTH = 46, 16
DOCUMENT_LINE = re.compile(r"^([LT]\d+) \| p(\d+) \| (.*)$")


def table_line(label: str, *cells: str) -> str:
    """``label`` left-aligned, every cell right-aligned in its own column ("" = empty cell)."""
    return label.ljust(LABEL_WIDTH) + "".join(cell.rjust(CELL_WIDTH) for cell in cells)


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def walk_line_items(data: dict, prefix: str = ""):
    """(CTR-01 path, {n, n_minus_1}) for every financial line of ``data``."""
    for key, node in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(node, dict) and set(node) == {"n", "n_minus_1"}:
            yield path, node
        elif isinstance(node, dict):
            yield from walk_line_items(node, path)


def demo_fields() -> dict[str, str]:
    """CTR-01 path -> "@label" for the 37 lines of data/bilan.pdf."""
    complete = load_fixture("balance_sheet_demo.json")
    sections = {key: complete[key] for key in ("balance_sheet", "income_statement")}
    return {path: "@" + item["n"]["source"]["label"] for path, item in walk_line_items(sections)}


def strip_reasons(node):
    """Copy of ``node`` without any ``reason`` key (reasons are free text, not compared)."""
    if isinstance(node, dict):
        return {key: strip_reasons(value) for key, value in node.items() if key != "reason"}
    if isinstance(node, list):
        return [strip_reasons(value) for value in node]
    return node


def all_numbers(node):
    """Every number anywhere in ``node`` (values and candidates)."""
    if isinstance(node, bool):
        return
    if isinstance(node, (int, float)):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from all_numbers(value)
    elif isinstance(node, list):
        for value in node:
            yield from all_numbers(value)


def document_lines(messages: list[dict]) -> list[tuple[str, int, str]]:
    """(id, page, text) of every line of the <document> block of the last user message."""
    user = [m["content"] for m in messages if m["role"] == "user"][-1]
    start, end = user.index("<document>"), user.index("</document>")
    lines = []
    for raw in user[start:end].splitlines():
        match = DOCUMENT_LINE.match(raw.strip())
        if match:
            lines.append((match.group(1), int(match.group(2)), match.group(3)))
    return lines


class MappingLLM(FakeLLMProvider):
    """Answers the mapping request by label. ``before``: raw replies sent first (str or LLMResponse)."""

    def __init__(self, fields: dict, company: object = None, *, before=(), params=None, extra=None):
        super().__init__()
        self.fields = fields
        self.company = company
        self.before = list(before)
        self.extra = extra or {}
        if params is not None:
            self.params = params

    def _resolve(self, value, ids: dict[str, str]):
        if callable(value):  # value(lines): lines = [(id, page, text)] of the <document> block
            return value(self.lines)
        if isinstance(value, list):
            return [self._resolve(item, ids) for item in value]
        if isinstance(value, str) and value.startswith("@"):
            return ids[value[1:]]
        return value

    def complete(self, messages, params=None, tools=None) -> LLMResponse:
        self.calls.append({"messages": list(messages), "params": params, "tools": tools})
        if self.before:
            item = self.before.pop(0)
            return item if isinstance(item, LLMResponse) else LLMResponse(
                text=item, usage=Usage(prompt_tokens=10, completion_tokens=5), finish_reason="stop")
        ids: dict[str, str] = {}
        self.lines = document_lines(messages)
        for line_id, _page, text in self.lines:
            ids.setdefault(text.strip(), line_id)
        reply = {
            "company_name": self._resolve(self.company, ids),
            "lines": {field: self._resolve(value, ids) for field, value in self.fields.items()},
            **self.extra,
        }
        return LLMResponse(text=json.dumps(reply, ensure_ascii=False),
                           usage=Usage(prompt_tokens=10, completion_tokens=5), finish_reason="stop")
