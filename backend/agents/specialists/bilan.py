"""Bilan agent (MVP-12): reads the uploaded balance sheet, picks its ratios and computes them with the calculer tool.

Its calculer is BILAN_CALCULATOR_TOOL (DAT-05): with a normalized balance sheet given to the
analysis, it computes the indicators of the library; without one, it is the plain calculator.
"""

from pathlib import Path

from agents.calculator_tool import BILAN_CALCULATOR_TOOL
from agents.documents import DOCUMENT_TOOLS

# Prompt path: specialists/ -> agents/ -> backend/ -> prompts/balance_sheet.md
PROMPT_FILE = Path(__file__).parent.parent.parent / "prompts" / "balance_sheet.md"


# 1. Read the agent's prompt from backend/prompts/balance_sheet.md
def read_system_prompt():
    with open(PROMPT_FILE, "r", encoding="utf-8") as file:
        return file.read()


# 2. The agent's tools: read the documents + calculate
tools = DOCUMENT_TOOLS + [BILAN_CALCULATOR_TOOL]


# 3. The agent's card, read by the orchestrator
SPEC = {
    "name": "bilan",
    "description": "Analyse le bilan déposé : rentabilité, endettement, liquidité et délai clients, chiffres calculés.",
    "system_prompt": read_system_prompt(),
    "tools": tools,
}
