"""Live check of the balance sheet extraction (DAT-01) with the real model (not a pytest test).

Usage, from the repo root:
    python backend/try_balance_extraction.py                       # data/bilan.pdf
    python backend/try_balance_extraction.py chemin.pdf --output resultat.json

Needs the key of the active provider (LLM_PROVIDER) in the repo .env; model of the role
« agents ». Prints the tokens, the time, the problems and the notes; on data/bilan.pdf, also the
differences with jarvis_tests/fixtures/balance_sheet_demo.json (values, statuses, sources).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from services.output_file import json_file

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_PDF = REPO_ROOT / "data" / "bilan.pdf"
DEMO_FIXTURE = REPO_ROOT / "jarvis_tests" / "fixtures" / "balance_sheet_demo.json"


def _flatten(node, path=""):
    """path -> value object ({status, value, source...}) of every value, without the reason."""
    if isinstance(node, dict) and "status" in node:
        return {path: {key: val for key, val in node.items() if key != "reason"}}
    if isinstance(node, dict):
        flat = {}
        for key, val in node.items():
            flat.update(_flatten(val, f"{path}.{key}" if path else key))
        return flat
    return {path: node}


def differences(result: dict, expected: dict) -> list[str]:
    got, want = _flatten(result), _flatten(expected)
    return [f"  {path}\n    obtenu  : {got.get(path)}\n    attendu : {want.get(path)}"
            for path in sorted(set(got) | set(want)) if got.get(path) != want.get(path)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Essai de l'extraction d'un bilan PDF avec le vrai modèle.")
    parser.add_argument("pdf", nargs="?", type=Path, default=DEMO_PDF, help="PDF (défaut : data/bilan.pdf)")
    parser.add_argument("--output", type=Path, help="écrit le JSON CTR-01 dans ce fichier (.json)")
    args = parser.parse_args(argv)
    if args.output:
        try:
            json_file(args.output)
        except ValueError as exc:
            parser.error(str(exc))

    load_dotenv(REPO_ROOT / ".env")  # before importing config, so the .env settings are used
    import config
    from extraction import ExtractionError, extract_balance_sheet
    from providers.factory import build_llm

    try:
        llm = build_llm(config.ROLE_AGENTS)
    except ValueError as exc:  # missing key: readable message from the factory
        print(f"Essai impossible : {exc}")
        return 1
    print(f"Fournisseur : {config.provider()} | modèle : {config.model_for(config.ROLE_AGENTS)}")
    print(f"PDF : {args.pdf}\n")

    start = time.perf_counter()
    try:
        result = extract_balance_sheet(args.pdf, llm)
    except ExtractionError as exc:  # no document: unreadable PDF, provider failure, unreadable answer
        print(f"Échec : {exc}")
        usage = getattr(exc, "usage", None)
        if usage is not None:
            print(f"Tokens déjà consommés : {usage.prompt_tokens} en entrée + "
                  f"{usage.completion_tokens} en sortie = {usage.total_tokens}")
        return 1
    elapsed = time.perf_counter() - start

    usage = result.usage
    print(f"Tokens : {usage.prompt_tokens} en entrée + {usage.completion_tokens} en sortie "
          f"= {usage.total_tokens} | durée : {elapsed:.1f} s\n")
    print(f"Problèmes ({len(result.problems)}) :")
    for problem in result.problems:
        period = f" [{problem['period']}]" if problem["period"] else ""
        print(f"  - {problem['field']}{period} : {problem['status']} ({problem['reason']})")
    print(f"\nNotes ({len(result.notes)}) :")
    for note in result.notes:
        print(f"  - {note}")

    if args.pdf.resolve() == DEMO_PDF.resolve():
        expected = json.loads(DEMO_FIXTURE.read_text(encoding="utf-8"))
        diff = differences(result.balance_sheet, expected)
        print(f"\nÉcarts avec la fixture de démo : {len(diff) or 'aucun'}")
        print("\n".join(diff))
    if args.output:
        args.output.write_text(json.dumps(result.balance_sheet, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nJSON écrit dans {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
