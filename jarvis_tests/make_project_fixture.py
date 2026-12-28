"""Rebuilds jarvis_tests/fixtures/echo_project_v1.json (CTR-03): ``python jarvis_tests/make_project_fixture.py``.

- ``analysis``: the demo PDF through the real API with a fake model, saved by the real code;
- ``balance_sheet``: jarvis_tests/fixtures/balance_sheet_demo.json;
- ``chat``: two invented exchanges, whose figures are those of the analysis;
- fixed dates and durations, so that the file only changes when the code does.

No network: the sector data comes from its local copy. Not a test: ``test_project_format.py`` calls it.
"""

from __future__ import annotations

import http.client
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
FIXTURE_FILE = HERE / "fixtures" / "echo_project_v1.json"
CHAT = [
    {"question": "Quel est le point le plus préoccupant, et d'où vient son chiffre ?",
     "answer": "Le taux de marge brute : 20,00 % cette année, contre 25,00 % l'année précédente (bilan.pdf, bilan "
               "normalisé, p. 2).",
     "tools": []},
    {"question": "Combien de jours de chiffre d'affaires représentent les créances clients ?",
     "answer": "80,54 jours (outil calculer, à partir de bilan.pdf, p. 1 et 2).",
     "tools": ["calculer"]},
]


def build_project() -> dict[str, Any]:
    from test_end_to_end_integration import analysed

    client, _view, _llm = analysed()
    saved = json.loads(client.get("/api/analysis/saved-file").content)
    saved["saved_at"] = "27/12/2026 22:30"
    for step in saved["trace"]:
        step["duration_ms"] = 1
    return {
        "format": "echo-project", "version": 1,
        "created_at": "2026-12-27T21:30:00Z", "expires_at": "2026-12-28T20:45:00Z",
        "not_exported": ["original_pdf", "document_text", "human_decisions"],
        "balance_sheet": json.loads((HERE / "fixtures" / "balance_sheet_demo.json").read_text(encoding="utf-8")),
        "balance_sheet_reason": None,
        "analysis": saved,
        "chat": CHAT,
    }


def _no_network(*_args: Any, **_kwargs: Any) -> None:
    raise OSError("no network when the fixture is built")


if __name__ == "__main__":
    sys.path[:0] = [str(HERE), str(HERE.parent / "backend")]
    os.environ["LLM_PROVIDER"] = "groq"   # no key is read: the model is fake
    urllib.request.urlopen = _no_network
    http.client.HTTPConnection.connect = _no_network
    FIXTURE_FILE.write_text(json.dumps(build_project(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{FIXTURE_FILE} : {FIXTURE_FILE.stat().st_size} octets")
