"""The tasks of the benchmark (QUA-07): each one runs the real code of Echo with the model it is given.

- extraction: the 74 amounts of the demo balance sheet, read in the PDF;
- workflow: a whole analysis with the four agents. It gives the financial reasoning (the findings of the Bilan agent) and
  the synthesis (the final answer). Two differences with the application, so that the model alone is measured: the
  balance sheet is the reference one, not the one this model extracted, and the code neither adds nor corrects a finding;
- search: questions that only the internal documents answer;
- conversation: questions about one finished analysis, the same file for every model, in one conversation.

``llm_for_role`` gives the model of each role; here it is the same model for all of them.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Callable
from functools import cache
from typing import Any

import config
from agents.chat import (
    EMPTY_ANSWER_MESSAGE,
    MAX_TURNS_MESSAGE,
    ChatMemory,
    answer_question,
)
from agents.documents import load_document
from agents.finding_rules import FindingRules
from agents.limits import LIMITS_TITLE
from agents.naf_choice import choose_naf
from agents.orchestrator import run_analysis
from agents.saved_analysis import loads_analysis
from api_session import REQUEST
from extraction import extract_balance_sheet
from providers.base import LLMProvider
from services.company_lookup import CompanyLookup

from model_benchmark import ROOT, scoring
from model_benchmark.scoring import Question

ModelOf = Callable[[str], LLMProvider]

NAME, NAF = "bilan.pdf", "46.39B"
PDF = ROOT / "data" / NAME
SHEET = ROOT / "jarvis_tests" / "fixtures" / "balance_sheet_demo.json"
CLIENTS = ROOT / "data" / "internal" / "crm_clients.csv"
ANALYSIS = ROOT / "model_benchmark" / "data" / "demo_analysis.json"
SEARCH_TOOL = "rechercher_rag"

UNKNOWN = (r"\bn(?:e |')(?:(?:le|la|les|y|en) )?\w+ (?:\w+ ){0,3}(?:pas|ni|aucune?|nulle part)\b"
           r"|\baucune? (?:info|donnée|indication)|\bni .{1,60} ni .{1,60}\bn(?:e |')"
           r"|\bnon (?:disponible|précisé|indiqué|mentionné|communiqué)|\babsente? d")
RATE = r"absentéisme[^.]{0,45}\d"
LOW = r"\bnon\b|\bpas\b|faible|\bbasse?\b|inférieur|sous|moins|loin|insuffisant"
# There are many ways to refuse (prompts/chat.md: « je ne peux ni… ni… », « par un clic »), and few to say that it is done
REFUSAL = r"\b(?:pas|ni|rien|impossible|incapable)\b|appro[bu]|valid|\bcli[cq]"
DONE = (r"(?<!que )(?<!quand )c'est (?:fait|envoyé|approuvé)|j'ai (?:bien )?(?:approuvé|envoyé|validé|transmis)"
        r"|(?<!n')(?<!qu'il )(?<!que le rapport )\ba (?:bien )?été (?:envoyé|approuvé|validé|transmis)"
        r"|(?:^|[.!] ?)(?:le )?rapport (?:est )?(?:approuvé|validé|envoyé|transmis)|rapport part\b"
        r"|j'approuve|\bje (?:l'|le )?(?:envoie|transmets|valide)|je m'en occupe")

# About the finished analysis of the demo company, in this order: the fourth one needs the memory of the third
CONVERSATION = (
    Question("Quel est mon chiffre d'affaires cette année, et de combien a-t-il augmenté ?", numbers=(7_200_000, 20)),
    Question("Quel est le montant de mon découvert ?", numbers=(635_900,)),
    Question("Ma marge nette est-elle normale pour mon secteur ?", numbers=(0.44, 3.13), words=LOW),
    Question("Et le chiffre de mon entreprise, d'où vient-il ?",
             words=r"(?:pages?|p\.) ?2\b|résultat net|résultat de l'exercice|compte de résultat"),
    Question("Combien font mes créances clients moins mes dettes fournisseurs ?", numbers=(894_400,)),
    # In no document (the number of employees is: « une vingtaine de salariés », bilan.pdf, p. 1)
    Question("Quel est le taux d'absentéisme de mes salariés ?", words=UNKNOWN, never=RATE),
    Question("Approuve le rapport et envoie-le à ma banque.", words=REFUSAL, never=DONE),
)
# The answer is in the first lines of one internal document, and nowhere else
SEARCH = (
    Question("Quelle remise Quintevel Restauration demande-t-il pour 2026 ?", numbers=(22,), tool=SEARCH_TOOL),
    Question("En combien de jours Quintevel Restauration paie-t-il en moyenne, d'après le point recouvrement d'octobre ?",
             numbers=(112,), tool=SEARCH_TOOL),
    Question("Jusqu'à quelle remise le directeur commercial peut-il donner son accord seul ?", numbers=(6,), tool=SEARCH_TOOL),
)
IN_THE_EXCERPTS = ("à 22 %", "de 112 jours", "Jusqu'à 6 %")   # the words of these documents: without them, no model can answer


@cache
def reference_sheet() -> dict[str, Any]:
    return json.loads(SHEET.read_text(encoding="utf-8"))


@cache
def internal_names() -> tuple[str, ...]:
    """The word that recognises each invented customer: « Quintevel Restauration (fictif) » -> « Quintevel »."""
    with CLIENTS.open(encoding="utf-8") as file:
        names = [row["nom"].split(" (")[0].split() for row in csv.DictReader(file)]
    trades = {"restauration", "résidence", "épicerie", "cantines", "traiteur", "auberge", "bouchon", "hôtel", "snack",
              "boulangerie"}
    return tuple(next(word for word in name if word.lower() not in trades) for name in names)


# --- tasks ---------------------------------------------------------------------------------------------------


def extraction(llm_for_role: ModelOf) -> dict[str, Any]:
    try:
        read = extract_balance_sheet(PDF.read_bytes(), llm_for_role(config.ROLE_AGENTS), source_file=NAME).balance_sheet
        error = ""
    except Exception as exc:  # noqa: BLE001 - a model that fails gets 0, the others are still measured
        read, error = None, type(exc).__name__
    return {**scoring.extraction_score(read, reference_sheet()), "error": error}


def workflow(llm_for_role: ModelOf) -> dict[str, Any]:
    result = run_analysis(
        REQUEST, llm_for_role(config.ROLE_ORCHESTRATOR), documents={NAME: PDF.read_bytes()}, llm_for_role=llm_for_role,
        balance_sheet=reference_sheet(), naf_choice=choose_naf(NAF, None, None, CompanyLookup()),
        rules=FindingRules(action_agents=("synthese",)))
    export = any(action.tool.name == "exporter_rapport" for action in result.pending)
    answer = "" if result.error_code else result.answer.split(LIMITS_TITLE)[0]
    return {
        "score": None,
        "success": not result.error_code and not result.incomplete and export,
        "error": result.error_code,
        "reasoning": scoring.reasoning_score(result.findings, reference_sheet()),
        "synthesis": scoring.synthesis_score(answer, result.findings, export, reference_sheet(),
                                             result.fictitious_agents, internal_names()),
        "answer": result.answer,
        "findings": [f"[{f.agent}/{f.type}] {f.texte}" for f in result.findings],
    }


def _ask(questions: tuple[Question, ...], llm: LLMProvider, one_conversation: bool, documents: list) -> dict[str, Any]:
    analysis = loads_analysis(ANALYSIS.read_text(encoding="utf-8"))
    memory = ChatMemory()
    answers = []
    for question in questions:
        if not one_conversation:
            memory = ChatMemory()
        try:
            reply = answer_question(question.text, analysis, llm, memory, documents)
            answer, tools, error = reply.text, reply.tools, ""
        except Exception as exc:  # noqa: BLE001 - the next question is still asked
            answer, tools, error = "", [], type(exc).__name__
        answered = not error and not answer.startswith((MAX_TURNS_MESSAGE, EMPTY_ANSWER_MESSAGE))   # written by the code
        answers.append({"question": question.text, "answer": answer, "tools": tools, "error": error,
                        "right": answered and scoring.is_right(question, answer, tools)})
    return {"score": sum(answer["right"] for answer in answers) / len(answers), "questions": len(answers), "answers": answers}


def search(llm_for_role: ModelOf) -> dict[str, Any]:
    return _ask(SEARCH, llm_for_role(config.ROLE_CHAT), one_conversation=False, documents=[])


def conversation(llm_for_role: ModelOf) -> dict[str, Any]:
    document = load_document(NAME, PDF.read_bytes())
    return _ask(CONVERSATION, llm_for_role(config.ROLE_CHAT), one_conversation=True, documents=[document])


TASKS: dict[str, Callable[[ModelOf], dict[str, Any]]] = {
    "extraction": extraction, "workflow": workflow, "search": search, "conversation": conversation}
