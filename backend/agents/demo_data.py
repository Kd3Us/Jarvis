"""The invented data of ``data/internal`` are for the demo only (DAT-13, D66).

They describe the company of ``data/bilan.pdf``: its sales, its customers, its e-mails. Beside the balance sheet of somebody else
they would pass for facts about that company, even marked « Fictif ». So any other file is analysed without the agents that
read them (``run_analysis``), and the chat about it has no search in them (``agents.chat``).
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

DEMO_DOCUMENT = Path(__file__).resolve().parents[2] / "data" / "bilan.pdf"

__all__ = ["DEMO_DOCUMENT", "is_demo"]


def is_demo(files: Iterable[bytes]) -> bool:
    """True when every file is the balance sheet of the demo, to the byte: neither its name nor its text can be enough.
    Without any file (a trial of ``run_analysis`` from the command line), nobody's balance sheet is analysed."""
    try:
        demo = DEMO_DOCUMENT.read_bytes()
    except OSError:
        return False
    return all(file == demo for file in files)
