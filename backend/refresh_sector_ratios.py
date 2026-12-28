"""Refresh the local copy of the INPI-BCE sector ratios (BEN-03, D32) from the real source.

Run by the team, never by the tests (they block the network), from the root of the repository:

    python backend/refresh_sector_ratios.py              # classes 4669 and 4639
    python backend/refresh_sector_ratios.py --naf 4669 4639

Reads data.economie.gouv.fr (public, no key), writes data/sector/ratios_inpi_bce_sectors.json
atomically. Nothing is written when the source fails or when a class comes back empty: the previous
copy stays. The copy is never written by hand. Standard library only.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from externals_api.base_api import ExternalApiError
from externals_api.data_economie import fetch_dataset_info, fetch_sector_ratios
from services.output_file import json_file
from tools.sector_copy import COPY_CLASSES, COPY_PATH, refresh_copy


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rafraîchit la copie locale des ratios sectoriels INPI-BCE.")
    parser.add_argument("--naf", nargs="+", default=list(COPY_CLASSES), help="classes NAF à 4 chiffres")
    parser.add_argument("--out", type=Path, default=COPY_PATH, help="fichier de la copie")
    arguments = parser.parse_args(argv)
    try:
        json_file(arguments.out)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        copy = refresh_copy(arguments.out, fetch_sector_ratios, fetch_dataset_info, date.today(),
                            tuple(arguments.naf))
    except (ExternalApiError, ValueError) as exc:
        print(f"Copie non écrite (l'ancienne reste) : {exc}", file=sys.stderr)
        return 1
    counts = ", ".join(f"{naf} : {sum(r['classe_naf'] == naf for r in copy['rows'])} lignes" for naf in copy["classes"])
    print(f"Copie écrite : {arguments.out}")
    print(f"Lue le {copy['retrieved_at']} ; {counts}")
    print(f"Jeu {copy['dataset']} ({copy['provider']}), {copy['license']}, "
          f"modifié le {copy['dataset_modified']}, données traitées le {copy['data_processed']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
