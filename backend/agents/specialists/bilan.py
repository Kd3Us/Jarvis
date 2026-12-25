"""Bilan agent (MVP-12): reads the uploaded balance sheet, picks its ratios and computes them with the calculer tool.

Its calculer is BILAN_CALCULATOR_TOOL (DAT-05): with a normalized balance sheet given to the
analysis, it computes the indicators of the library; without one, it is the plain calculator.

Two prompts (DAT-07): ``system_prompt`` (balance_sheet.md, free formulas) without a normalized
balance sheet; ``prompt_avec_bilan`` (balance_sheet_indicators.md, indicator_id only, figures
filled by the code) with one.
"""

from pathlib import Path

from agents.calculator_tool import BILAN_CALCULATOR_TOOL
from agents.documents import DOCUMENT_TOOLS

# Prompt path: specialists/ -> agents/ -> backend/ -> prompts/balance_sheet.md
PROMPT_FILE = Path(__file__).parent.parent.parent / "prompts" / "balance_sheet.md"
INDICATOR_PROMPT_FILE = PROMPT_FILE.with_name("balance_sheet_indicators.md")


# 1. Read the agent's prompts from backend/prompts/
def read_system_prompt(path=PROMPT_FILE):
    with open(path, "r", encoding="utf-8") as file:
        return file.read()


# 2. The agent's tools: read the documents + calculate
tools = DOCUMENT_TOOLS + [BILAN_CALCULATOR_TOOL]


# 3. The agent's card, read by the orchestrator
SPEC = {
    "name": "bilan",
    "description": "Analyse le bilan déposé : rentabilité, endettement, liquidité et créances clients, chiffres calculés.",
    "system_prompt": read_system_prompt(),
    "prompt_avec_bilan": read_system_prompt(INDICATOR_PROMPT_FILE),
    "tools": tools,
}
