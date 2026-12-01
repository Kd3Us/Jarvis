"""Agent Bilan (MVP-12) : lit le bilan déposé, choisit ses ratios et les calcule avec l'outil calculer."""

from pathlib import Path

from agents.calculator_tool import CALCULATOR_TOOL
from agents.documents import DOCUMENT_TOOLS

# Chemin du prompt : specialists/ -> agents/ -> backend/ -> prompts/balance_sheet.md
PROMPT_FILE = Path(__file__).parent.parent.parent / "prompts" / "balance_sheet.md"


# 1. Lire le prompt de l'agent dans backend/prompts/balance_sheet.md
def read_system_prompt():
    with open(PROMPT_FILE, "r", encoding="utf-8") as file:
        return file.read()


# 2. Les outils de l'agent : lire les documents + calculer
tools = DOCUMENT_TOOLS + [CALCULATOR_TOOL]


# 3. La fiche de l'agent, lue par l'orchestrateur
SPEC = {
    "name": "bilan",
    "description": "Analyse le bilan déposé : rentabilité, endettement, liquidité et délai clients, chiffres calculés.",
    "system_prompt": read_system_prompt(),
    "tools": tools,
}