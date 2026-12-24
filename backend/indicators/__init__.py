"""Bibliothèque d'indicateurs financiers (DAT-04), en Python pur.

Toutes les formules sont ici, dans du code testé (jarvis_tests/test_indicators.py) : aucun
modèle ne calcule ni ne modifie un indicateur. Entrée : un bilan normalisé CTR-01. Sortie : un
IndicatorResult, « computed » avec un nombre arrondi à 2 décimales, ou « not_computable » avec
une raison (« not computable: missing X ») et jamais de nombre.

Aucun import de LLM ni d'autre module du projet. Rien n'est branché dans les agents ni dans
l'API (DAT-05).
"""

from .base import Indicator, IndicatorResult
from .registry import REGISTRY, compute, compute_all

__all__ = ["REGISTRY", "Indicator", "IndicatorResult", "compute", "compute_all"]
