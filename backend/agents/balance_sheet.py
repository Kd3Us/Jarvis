from pathlib import Path

from tools.calculator import Calculator

from agents.documents import DOCUMENT_TOOLS
from agents.tools import Tool

MAX_FORMULA_CHARS = 200
PROMPT_FILE = Path(__file__).parent.parent / "prompts" / "balance_sheet.md"


class CalculatorTool(Tool):

    def __init__(self):
        super().__init__(
            name="calculer",
            description="Calcule une formule (+ - * / et parenthèses). Utilise-le pour tout calcul, "
            + "jamais de tête. Nombres sans espace ni virgule : 1850000, 58.92.",
            parameters={
                "type": "object",
                "properties": {"formule": {"type": "string"}},
                "required": ["formule"],
                "additionalProperties": False,
            },
        )
        self.calculator = Calculator()

    def execute(self, arguments):
        formule = arguments["formule"]

        if len(formule) > MAX_FORMULA_CHARS:
            raise ValueError("Formule trop longue : " + str(MAX_FORMULA_CHARS) + " caractères maximum.")


        resultat = self.calculator.calculate(formule)

        return {
            "formule": formule,
            "resultat": round(resultat, 2),
            "source": "outil calculer",
        }


def read_system_prompt():
    with open(PROMPT_FILE, "r", encoding="utf-8") as file:
        return file.read()


CALCULATOR_TOOL = CalculatorTool()

tools = DOCUMENT_TOOLS + [CALCULATOR_TOOL]

SPEC = {
    "name": "bilan",
    "description": "Analyse le bilan déposé : rentabilité, endettement, liquidité et délai clients, chiffres calculés.",
    "system_prompt": read_system_prompt(),
    "tools": tools,
}
