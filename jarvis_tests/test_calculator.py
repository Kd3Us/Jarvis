import pytest
from tools.calculator import Calculator, CalculatorError


@pytest.fixture
def calculator():
    return Calculator()


# 1. Les opérations de base
def test_addition(calculator):
    assert calculator.calculate("2 + 3") == 5


def test_subtraction(calculator):
    assert calculator.calculate("10 - 4") == 6


def test_multiplication(calculator):
    assert calculator.calculate("6 * 7") == 42


def test_division(calculator):
    assert calculator.calculate("10 / 4") == 2.5


# 2. Priorité des opérations, parenthèses, nombres négatifs et décimaux
def test_operator_priority(calculator):
    assert calculator.calculate("2 + 3 * 4") == 14


def test_parentheses(calculator):
    assert calculator.calculate("(2 + 3) * 4") == 20


def test_negative_number(calculator):
    assert calculator.calculate("-5 + 2") == -3


def test_decimal_numbers(calculator):
    assert calculator.calculate("1.5 * 2") == 3.0


# 3. Division par zéro
def test_division_by_zero_raises_error(calculator):
    with pytest.raises(CalculatorError):
        calculator.calculate("5 / 0")


def test_division_by_zero_expression_raises_error(calculator):
    with pytest.raises(CalculatorError):
        calculator.calculate("5 / (2 - 2)")


# 4. Formules invalides
def test_empty_formula_raises_error(calculator):
    with pytest.raises(CalculatorError):
        calculator.calculate("   ")


def test_syntax_error_raises_error(calculator):
    with pytest.raises(CalculatorError):
        calculator.calculate("2 + * 3")


def test_text_raises_error(calculator):
    with pytest.raises(CalculatorError):
        calculator.calculate("'bonjour'")


def test_power_is_not_allowed(calculator):
    with pytest.raises(CalculatorError):
        calculator.calculate("2 ** 3")


# 5. Sécurité : aucun code Python ne doit être exécuté
def test_function_call_is_refused(calculator):
    with pytest.raises(CalculatorError):
        calculator.calculate("__import__('os').system('ls')")


def test_variable_is_refused(calculator):
    with pytest.raises(CalculatorError):
        calculator.calculate("x + 1")