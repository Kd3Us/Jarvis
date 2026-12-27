"""BEN-01 (D31): the extraction package loads its pipeline lazily.

Importing the light modules used by the agents and the API (``extraction.document_company``,
``extraction.validation``) or ``agents.orchestrator`` never loads ``extraction.builder`` nor
``extraction.llm_mapping``. Checked in a separate Python process: the ``sys.modules`` of pytest
already holds every module imported by the other tests. Minimal environment, no ``.env`` read.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
HEAVY = ("extraction.builder", "extraction.llm_mapping")


def loaded_after(module: str) -> dict:
    code = (
        "import importlib, json, sys; "
        f"importlib.import_module({module!r}); "
        f"print(json.dumps({{name: name in sys.modules for name in {list(HEAVY)!r}}}))"
    )
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ}
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env,
                         capture_output=True, text=True, check=True, timeout=120)
    return json.loads(out.stdout.strip().splitlines()[-1])


@pytest.mark.unit
@pytest.mark.parametrize("module", ["extraction.document_company", "extraction.validation", "agents.orchestrator"])
def test_importing_does_not_load_the_extraction_pipeline(module):
    assert loaded_after(module) == {name: False for name in HEAVY}


@pytest.mark.unit
def test_the_public_names_still_load_the_pipeline_on_first_use():
    assert loaded_after("extraction") == {name: False for name in HEAVY}
    code = ("import sys; from extraction import extract_balance_sheet, BalanceSheetExtraction, ExtractionError; "
            "print(all(name in sys.modules for name in ('extraction.builder', 'extraction.llm_mapping')))")
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ}
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env,
                         capture_output=True, text=True, check=True, timeout=120)
    assert out.stdout.strip().splitlines()[-1] == "True"
