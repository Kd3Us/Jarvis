"""Rebuilds model_benchmark/data/demo_analysis.json (QUA-07): ``python jarvis_tests/make_benchmark_analysis.py``.

The finished analysis of the demo company that every model is questioned about: the demo PDF through the real API, with
a fake model that records the twelve indicators, one customer of the internal data, the two margins of the sector and
two actions. The values, the sources and « Limites » are written by the real code; the dates and the durations are fixed,
so that the file only changes when the code does. No network: the sector data comes from its local copy.
Not a test: ``test_model_benchmark.py`` calls it.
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
ROOT = HERE.parent
FILE = ROOT / "model_benchmark" / "data" / "demo_analysis.json"

NAMES = {
    "growth.revenue_yoy_pct": "Le chiffre d'affaires progresse",
    "profitability.gross_margin_pct": "Le taux de marge brute",
    "profitability.operating_margin_pct": "La marge d'exploitation",
    "profitability.net_margin_pct": "La marge nette",
    "liquidity.current_ratio": "Le ratio de liquidité générale",
    "liquidity.quick_ratio": "Le ratio de liquidité réduite",
    "liquidity.working_capital": "Le fonds de roulement",
    "solvency.financial_debt_to_equity": "La dette financière sur capitaux propres",
    "solvency.equity_ratio_pct": "L'autonomie financière",
    "efficiency.receivables_days": "Les créances clients en jours de chiffre d'affaires",
    "efficiency.inventory_days": "Les stocks en jours d'achats",
    "efficiency.payables_days": "Les dettes fournisseurs en jours d'achats",
}
ANSWER = ("## Ce qui va bien\nLe chiffre d'affaires progresse de 20,00 % (bilan.pdf).\n"
          "## Ce qui va mal\nLe taux de marge brute passe de 25,00 % à 20,00 % et la marge nette tombe à 0,44 % (bilan.pdf).\n"
          "## Quoi faire\nRevoir les remises, puis relancer les clients en retard.")


def _shown(value: dict[str, Any]) -> str:
    number = f"{value['number']:,.2f}".replace(",", " ").replace(".", ",")
    return number + {"percent": " %", "days": " jours", "EUR": " €"}.get(value["unit"], "")


def _bilan_findings() -> list[dict[str, str]]:
    from indicators import compute_all

    from model_benchmark import scoring, tasks

    sheet = tasks.reference_sheet()
    now, before = compute_all(sheet, "n"), compute_all(sheet, "n_minus_1")
    found = []
    for name, side in scoring.expected_sides(sheet).items():
        texte = f"{NAMES[name]} de {_shown(now[name].value)}." if before[name].value is None else (
            f"{NAMES[name]} : {_shown(now[name].value)} cette année, contre {_shown(before[name].value)} l'année précédente.")
        found.append({"type": side or scoring.BAD, "texte": texte, "indicator_id": name})
    return found


def build_analysis() -> dict[str, Any]:
    from test_agents_orchestrator import record, text, tool_call
    from test_end_to_end_integration import agents_llm, analysed

    sector = [{"type": "mauvais", "texte": f"{name} est sous la médiane du secteur.", "indicateur_secteur": key}
              for name, key in (("Le taux de marge brute", "marge_brute_pct"), ("La marge nette", "marge_nette_pct"))]
    customer = {"type": "mauvais", "texte": "Un seul client pèse 38 % des ventes.", "source": "crm_clients.csv"}
    actions = [{"type": "action", "texte": words, "source": "constats du Bilan"}
               for words in ("Revoir les remises accordées aux clients.", "Relancer les clients en retard de paiement.")]
    agents = agents_llm(bilan=[record(*_bilan_findings())], interne=[record(customer)], benchmark=[record(*sector)],
                        synthese=[record(*actions), tool_call("exporter_rapport", format="markdown"), text("Fini.")])
    agents.scripts["orchestrateur"][-1] = text(ANSWER)
    client, _view, _llm = analysed(agents=agents)
    saved = json.loads(client.get("/api/analysis/saved-file").content)
    saved["saved_at"] = "28/12/2026 02:00"
    for step in saved["trace"]:
        step["duration_ms"] = 1
    return saved


def _no_network(*_args: Any, **_kwargs: Any) -> None:
    raise OSError("no network when the file is built")


if __name__ == "__main__":
    sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "backend")]
    os.environ["LLM_PROVIDER"] = "groq"   # no key is read: the model is fake
    urllib.request.urlopen = _no_network
    http.client.HTTPConnection.connect = _no_network
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(build_analysis(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{FILE} : {FILE.stat().st_size} octets")
