"""INT-01 (D36): the balance sheet of the uploaded PDF is read before the agents, and never loses the analysis.

``services.balance_sheet_reader.read_balance_sheet(name, data, llm)`` is the only caller of the
extraction (DAT-01) in the application. It never raises: it gives the normalized balance sheet
(CTR-01), or a closed reason (``REASONS``) and no balance sheet. Tokens and answered model calls are
kept in both cases, so the cost shown on screen stays true.

A balance sheet on which no indicator is computable is not given to the agents: the Bilan reads the
document itself, as before INT-01.

Fake model, no network. Written before the implementation (D13).
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from extraction.errors import InvalidOutputError
from extraction_fakes import MappingLLM, demo_fields, load_fixture, walk_line_items
from fakes import FakeLLMProvider
from pdf_samples import make_blank_pdf, make_text_pdf
from providers.base import LLMResponse, Usage
from services import balance_sheet_reader as reader
from services.balance_sheet_reader import SheetReading, read_balance_sheet
from test_agents_orchestrator import rate_limit_error

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
SAMPLE = (ROOT / "data" / "bilan.pdf").read_bytes()
HEAVY = ("extraction.builder", "extraction.llm_mapping")
LETTER = make_text_pdf([["Courrier à l'attention du gérant", "Merci pour votre commande du mois dernier."]])


def amounts(sheet: dict) -> dict[str, tuple]:
    sections = {name: sheet[name] for name in ("balance_sheet", "income_statement")}
    return {path: (item["n"]["value"], item["n_minus_1"]["value"]) for path, item in walk_line_items(sections)}


# --- 1. a readable balance sheet ------------------------------------------------------------------


@pytest.mark.integration
def test_the_demo_pdf_gives_its_normalized_balance_sheet():
    llm = MappingLLM(demo_fields())
    reading = read_balance_sheet("bilan.pdf", SAMPLE, llm)
    assert isinstance(reading, SheetReading)
    assert reading.reason == ""
    assert amounts(reading.balance_sheet) == amounts(load_fixture("balance_sheet_demo.json"))
    assert reading.balance_sheet["document"]["source_file"] == "bilan.pdf"
    assert (reading.calls, reading.usage.total_tokens) == (1, 15)
    assert len(llm.calls) == 1


@pytest.mark.integration
def test_a_second_attempt_of_the_model_is_counted():
    cut = LLMResponse(text='{"lines": {', usage=Usage(10, 5), finish_reason="length")
    reading = read_balance_sheet("bilan.pdf", SAMPLE, MappingLLM(demo_fields(), before=[cut]))
    assert reading.balance_sheet is not None
    assert (reading.calls, reading.usage.total_tokens) == (2, 30)


# --- 2. a failure gives a closed reason, never an exception ---------------------------------------


def failing(name: str):
    """(PDF, fake model, answered calls, tokens) of each failure."""
    return {
        "scanned_pdf": (make_blank_pdf(1), MappingLLM({}), 0, 0),
        "no_statement_table": (LETTER, MappingLLM({}), 0, 0),
        "model_unavailable": (SAMPLE, FakeLLMProvider(error=rate_limit_error()), 0, 0),
        "model_answer_unreadable": (SAMPLE, FakeLLMProvider(["Voici le bilan.", "Je ne sais pas."]), 2, 30),
        "no_computable_indicator": (SAMPLE, MappingLLM({}), 1, 15),
    }[name]


@pytest.mark.integration
@pytest.mark.parametrize("reason", ["scanned_pdf", "no_statement_table", "model_unavailable",
                                    "model_answer_unreadable", "no_computable_indicator"])
def test_each_failure_has_its_reason_and_keeps_its_cost(reason):
    pdf, llm, calls, tokens = failing(reason)
    reading = read_balance_sheet("bilan.pdf", pdf, llm)
    assert reading.balance_sheet is None
    assert reading.reason == reason
    assert reason in reader.REASONS
    assert (reading.calls, reading.usage.total_tokens) == (calls, tokens)


@pytest.mark.integration
def test_the_cost_of_a_first_answer_is_kept_when_the_provider_then_fails():
    class Failing(FakeLLMProvider):
        def complete(self, messages, params=None, tools=None):
            if self.calls:
                raise rate_limit_error()
            return super().complete(messages, params, tools)

    reading = read_balance_sheet("bilan.pdf", SAMPLE, Failing(["illisible"]))
    assert (reading.reason, reading.calls, reading.usage.total_tokens) == ("model_unavailable", 1, 15)


@pytest.mark.unit
@pytest.mark.parametrize(("error", "reason"), [(InvalidOutputError("schéma"), "invalid_output"),
                                               (RuntimeError("panne"), "read_failed"),
                                               (ValueError("pdf"), "read_failed")])
def test_a_wrong_output_or_an_unexpected_error_never_raises(monkeypatch, error, reason):
    from extraction import pipeline

    def broken(_sheet):
        raise error

    monkeypatch.setattr(pipeline, "validate", broken)
    reading = read_balance_sheet("bilan.pdf", SAMPLE, MappingLLM(demo_fields()))
    assert (reading.balance_sheet, reading.reason) == (None, reason)


@pytest.mark.unit
def test_a_file_that_is_not_a_pdf_never_raises():
    assert read_balance_sheet("x.pdf", b"pas un pdf", MappingLLM({})).reason == "read_failed"


@pytest.mark.unit
def test_the_reasons_are_a_closed_list_without_duplicate():
    assert set(reader.REASONS) == {"scanned_pdf", "no_statement_table", "model_unavailable", "model_answer_unreadable",
                                   "invalid_output", "no_computable_indicator", "read_failed"}
    assert len(reader.REASONS) == len(set(reader.REASONS))


# --- 3. what is logged, what is loaded ------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize(("pdf", "reason"), [(SAMPLE, "-"), (LETTER, "no_statement_table")])
def test_one_log_line_with_codes_and_numbers_only(caplog, pdf, reason):
    with caplog.at_level(logging.INFO, logger="services.balance_sheet_reader"):
        read_balance_sheet("bilan confidentiel.pdf", pdf, MappingLLM(demo_fields()))
    [line] = [r.getMessage() for r in caplog.records if r.name == "services.balance_sheet_reader"]
    assert line.startswith("balance_sheet_read ")
    assert f"reason={reason} " in line
    assert "calls=" in line and "tokens=" in line and "duration_ms=" in line
    assert "confidentiel" not in line and "Courrier" not in line


@pytest.mark.unit
def test_importing_the_reader_does_not_load_the_extraction_pipeline():
    code = ("import importlib, json, sys; importlib.import_module('services.balance_sheet_reader'); "
            f"print(json.dumps([name for name in {list(HEAVY)!r} if name in sys.modules]))")
    env = {name: os.environ[name] for name in ("PATH", "SYSTEMROOT") if name in os.environ}
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env,
                         capture_output=True, text=True, check=True, timeout=120)
    assert json.loads(out.stdout.strip().splitlines()[-1]) == []


@pytest.mark.unit
def test_the_reader_does_not_depend_on_the_agents():
    source = (BACKEND / "services" / "balance_sheet_reader.py").read_text(encoding="utf-8")
    assert "from agents" not in source and "import agents" not in source
