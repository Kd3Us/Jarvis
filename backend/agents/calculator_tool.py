"""Outil « calculer » : donne au modèle la calculatrice sûre (MVP-11). Réutilisable par tous les agents."""

from tools.calculator import Calculator

from agents.tools import Tool

MAX_FORMULA_CHARS = 200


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

        resultat = round(resultat, 2)

        return {
            "formule": formule,
            "resultat": resultat,
            "source": "outil calculer",
        }


CALCULATOR_TOOL = CalculatorTool()