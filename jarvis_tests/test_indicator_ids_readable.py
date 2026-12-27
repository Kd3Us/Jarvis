"""UX-10 : le frontend lit les identifiants du registre DAT-04 comme du texte.

frontend/tests/unit/indicator-texts.test.ts extrait de backend/indicators/registry.py chaque
``indicator_id="…"`` et exige un libellé, une explication et un détail en FR et en EN pour chacun.
Ce test garantit que cette lecture trouve exactement les identifiants de REGISTRY : un indicateur
construit autrement (boucle, variable) ne peut pas échapper au contrôle du frontend.
Écrit avant l'implémentation (D13).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from indicators import REGISTRY

ROOT = Path(__file__).resolve().parent.parent
REGISTRY_FILE = ROOT / "backend" / "indicators" / "registry.py"
# La même expression que frontend/tests/unit/indicator-texts.test.ts
ID_PATTERN = re.compile(r'indicator_id="([^"]+)"')


@pytest.mark.unit
def test_the_text_reading_finds_exactly_the_registry_ids():
    found = ID_PATTERN.findall(REGISTRY_FILE.read_text(encoding="utf-8"))
    assert sorted(found) == sorted(REGISTRY)
    assert len(found) == len(set(found))


@pytest.mark.unit
def test_the_frontend_test_uses_the_same_pattern():
    test_file = ROOT / "frontend" / "tests" / "unit" / "indicator-texts.test.ts"
    assert '/indicator_id="([^"]+)"/g' in test_file.read_text(encoding="utf-8")
