"""Outil « calculer » : donne au modèle la calculatrice sûre (MVP-11). Réutilisable par tous les agents."""

from tools.calculator import Calculator

from agents.tools import Tool

MAX_FORMULA_CHARS = 200


# 1. L'outil « calculer » : le modèle l'appelle pour faire ses calculs
class CalculatorTool(Tool):

    def __init__(self):
        # 1.1 Donner à l'outil son nom, sa description et le format de son argument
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
        # 1.2 Garder une calculatrice pour faire les calculs
        self.calculator = Calculator()

    def execute(self, arguments):
        # 1.3 Récupérer la formule envoyée par le modèle
        formule = arguments["formule"]

        # 1.4 Refuser une formule trop longue
        if len(formule) > MAX_FORMULA_CHARS:
            raise ValueError("Formule trop longue : " + str(MAX_FORMULA_CHARS) + " caractères maximum.")

        # 1.5 Calculer (si la formule est fausse, la calculatrice lève une erreur renvoyée au modèle)
        resultat = self.calculator.calculate(formule)

        # 1.6 Renvoyer le résultat arrondi et la formule, que le modèle recopie dans son constat
        return {
            "formule": formule,
            "resultat": round(resultat, 2),
            "source": "outil calculer",
        }


# 2. Un seul outil, partagé par tous les agents qui calculent
CALCULATOR_TOOL = CalculatorTool()