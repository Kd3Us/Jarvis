"""QUA-07: the same tasks, on the same data, for every candidate model. Run from the root of the repository:
``python -m model_benchmark.run --help``. It is a tool of the team, not a part of the application."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))
