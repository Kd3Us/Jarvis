import ast


class CalculatorError(Exception):
    """Erreur levée quand la formule ne peut pas être calculée."""


class Calculator:

    def calculate(self, formula):
        if formula.strip() == "":
            raise CalculatorError("La formule est vide.")

        try:
            tree = ast.parse(formula, mode="eval") 
        except SyntaxError:
            raise CalculatorError("La formule est invalide : " + formula)

        return self._evaluate(tree.body)

    def _evaluate(self, node):
        if isinstance(node, ast.Constant):
            if type(node.value) == int or type(node.value) == float:
                return node.value
            raise CalculatorError("La formule ne doit contenir que des nombres.")

        if isinstance(node, ast.UnaryOp):
            value = self._evaluate(node.operand)
            if isinstance(node.op, ast.USub):
                return -value
            if isinstance(node.op, ast.UAdd):
                return value
            
        if isinstance(node, ast.BinOp):
            left = self._evaluate(node.left)
            right = self._evaluate(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                if right == 0:
                    raise CalculatorError("Division par zéro impossible.")
                return left / right

        raise CalculatorError("Opération non autorisée dans la formule.")