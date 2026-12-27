"""INT-01 (D36): the sentences of the agents are readable, their numbers do not change.

``agents.readable_text.readable_text``: decimal comma, thousands grouped, one space before the unit,
« € » for EUR, no « ratio » after a number, « contre » for « vs », and no technical file name in a
sentence. It is applied by the code to the text of every finding when it is recorded, to the final
answer, and to the figure only where it is shown (the recorded figure stays as the model or the code
wrote it).

What is not a figure never changes: years, dates, NAF codes, SIREN, SIRET, postal codes, identifiers.

Fake model, no network. Written before the implementation (D13).
"""

from __future__ import annotations

import pytest
from agents.findings import Finding
from agents.orchestrator import AnalysisResult, run_analysis
from agents.readable_text import readable_text
from agents.report import build_report_markdown
from agents.text_numbers import find_numbers
from analysis_view import grouped_findings
from test_agents_orchestrator import RoutedFakeLLM, record, spec, text, tool_call

# --- 1. numbers ------------------------------------------------------------------------------------

NUMBERS = [
    # the three cases seen on a real analysis (INT-01, point 4)
    ("La marge d'exploitation est de 0.9 % cette année.", "La marge d'exploitation est de 0,9 % cette année."),
    ("Dette sur capitaux propres : 1.33 ratio.", "Dette sur capitaux propres : 1,33."),
    ("Créances de 809900 EUR vs 192300 EUR.", "Créances de 809 900 € contre 192 300 €."),
    # at the very start of a sentence
    ("0.9 % de marge d'exploitation.", "0,9 % de marge d'exploitation."),
    ("-3.43 points sur un an.", "-3,43 points sur un an."),
    # unit
    ("Marge de 20% contre 25%.", "Marge de 20 % contre 25 %."),
    ("Un délai de 80.54jours.", "Un délai de 80,54 jours."),
    ("Un total de 1 083 000 EUR.", "Un total de 1 083 000 €."),
    ("Un total de 1.083.000 €.", "Un total de 1 083 000 €."),
    ("Un total de 1\u202f083\u202f000\u00a0€.", "Un total de 1 083 000 €."),
    ("Un écart de -1250.5 EUR.", "Un écart de -1 250,5 €."),
    ("Un besoin de 1.1 M€.", "Un besoin de 1,1 M€."),
    ("Un besoin de 1,1 millions d'euros.", "Un besoin de 1,1 millions d'euros."),
    ("Soit 2000 euros par mois.", "Soit 2 000 euros par mois."),
    # large amounts without unit
    ("Le chiffre d'affaires passe à 6000000.", "Le chiffre d'affaires passe à 6 000 000."),
    ("Ratio de 1,26 ratio (1,65 ratio avant).", "Ratio de 1,26 (1,65 avant)."),
    ("Dette : 1.33 vs. 0.32 avant.", "Dette : 1,33 contre 0,32 avant."),
]


@pytest.mark.unit
@pytest.mark.parametrize(("raw", "expected"), NUMBERS)
def test_a_number_is_written_the_french_way(raw, expected):
    assert readable_text(raw) == expected


UNCHANGED = [
    "Exercice clos le 31/12/2025, comparé à 2024.",
    "Lu le 2026-12-27 dans la source.",
    "Clôture au 31.12.2025.",
    "Code NAF 46.39B, classe 46.39.",
    "SIREN 123456782, SIRET 35600000000048.",
    "Entrepôt de 69007 Lyon.",
    "Le client CL-001 et la facture F2025-118.",
    "Entre le 1er quartile et la médiane, en N-1.",
    "Les 3 ratios se dégradent.",
    "Un seuil de 1.083 reste ambigu.",
    "La formule (19.5+20.5)/2 est citée telle quelle.",
    "Un ratio de liquidité de 1,26 cette année.",
    "Marge brute de 20,00 % contre 25,00 % : baisse de 5,00 points.",
    "Aucun nombre ici.",
]


@pytest.mark.unit
@pytest.mark.parametrize("sentence", UNCHANGED)
def test_what_is_not_a_figure_or_is_already_readable_never_changes(sentence):
    assert readable_text(sentence) == sentence


@pytest.mark.unit
@pytest.mark.parametrize("raw", [raw for raw, _expected in NUMBERS])
def test_the_values_never_change_and_a_second_pass_changes_nothing(raw):
    once = readable_text(raw)
    assert readable_text(once) == once
    assert [n.value for n in find_numbers(once)] == [n.value for n in find_numbers(raw)]


@pytest.mark.unit
def test_a_number_at_the_very_start_of_a_text_is_found():
    [first, second] = find_numbers("20,00 % cette année contre 25,00 %.")
    assert (first.start, first.value, first.unit) == (0, 20.0, "percent")
    assert second.value == 25.0
    assert find_numbers("46.39B est un code") == []
    assert find_numbers("2025 est une année") == []


# --- 2. file names ---------------------------------------------------------------------------------

FILE_NAMES = [
    # the case seen on a real analysis (INT-01, point 5)
    ("Sous le seuil de 1 (repère recopié de la fiche interne interpretation_ratios.md).", "Sous le seuil de 1."),
    ("Marge en baisse (bilan.pdf, page 2 ; repère : interpretation_ratios.md).",
     "Marge en baisse (bilan.pdf, page 2)."),
    ("Remise élevée (crm_clients.csv, colonne remise).", "Remise élevée (colonne remise)."),
    ("Selon la fiche interpretation_ratios.md, le risque monte.", "Selon la fiche interne, le risque monte."),
    ("Selon la fiche interne interpretation_ratios.md, le risque monte.", "Selon la fiche interne, le risque monte."),
    ("D'après notes/2025-10-remises.md, les remises montent.", "D'après un document interne, les remises montent."),
]


@pytest.mark.unit
@pytest.mark.parametrize(("raw", "expected"), FILE_NAMES)
def test_a_technical_file_name_leaves_the_sentence(raw, expected):
    assert readable_text(raw) == expected
    assert readable_text(expected) == expected


@pytest.mark.unit
def test_the_uploaded_document_keeps_its_name_and_a_text_is_never_emptied():
    assert readable_text("Lu dans bilan.pdf, page 1.") == "Lu dans bilan.pdf, page 1."
    assert readable_text("(interpretation_ratios.md)") == "(interpretation_ratios.md)"
    assert readable_text("") == ""


@pytest.mark.unit
def test_the_lines_of_a_markdown_answer_are_kept():
    answer = "## Ce qui va bien\n- CA : +20.0 %\n\n## Ce qui va mal\n1. Marge de 0.9 %\n2. Dette de 1.33 ratio\n"
    assert readable_text(answer) == ("## Ce qui va bien\n- CA : +20,0 %\n\n## Ce qui va mal\n"
                                     "1. Marge de 0,9 %\n2. Dette de 1,33\n")


# --- 3. where the code applies it ------------------------------------------------------------------

CONSTAT = {"type": "mauvais", "texte": "Marge de 0.9 % vs 4.33 % (fiche interpretation_ratios.md).",
           "source": "notes/interpretation_ratios.md, ligne 3", "chiffre": "0.9 %", "formule": "54000/6000000*100"}


def analysis() -> AnalysisResult:
    specs = [spec("bilan")]
    answer = "## Ce qui va bien\nCA de 6000000 EUR.\n## Ce qui va mal\nMarge de 0.9 %.\n## Quoi faire\nAgir."
    llm = RoutedFakeLLM(specs, [tool_call("agent_bilan", mission="m"), text(answer)], bilan=[record(CONSTAT)])
    return run_analysis("Analyse", llm, specialists=specs)


@pytest.mark.integration
def test_the_text_is_cleaned_when_recorded_and_the_figure_only_where_it_is_shown():
    result = analysis()
    [finding] = result.findings
    assert finding.texte == "Marge de 0,9 % contre 4,33 %."
    assert (finding.chiffre, finding.formule, finding.source) == (CONSTAT["chiffre"], CONSTAT["formule"],
                                                                  CONSTAT["source"])   # the record stays raw
    [shown] = [row for _title, rows in grouped_findings(result) for row in rows]
    assert shown["Chiffre"] == "0,9 %"
    assert "Chiffre : 0,9 %." in build_report_markdown(result)


@pytest.mark.integration
def test_the_positions_of_the_numbers_are_those_of_the_recorded_text():
    [finding] = analysis().findings
    assert [finding.texte[n["start"]:n["end"]] for n in finding.text_numbers] == ["0,9 %", "4,33 %"]


@pytest.mark.integration
def test_the_final_answer_is_readable_too():
    answer = analysis().answer
    assert "CA de 6 000 000 €." in answer and "Marge de 0,9 %." in answer


@pytest.mark.unit
def test_a_finding_built_by_the_code_is_shown_unchanged():
    line = ("20,00 % contre une médiane de 20,44 % (exercice 2021), écart -0,44 points, "
            "entre le 1er quartile et la médiane")
    result = AnalysisResult(answer="x", findings=[Finding("mauvais", "t", "s", chiffre=line, agent="benchmark")])
    [shown] = [row for _title, rows in grouped_findings(result) for row in rows]
    assert shown["Chiffre"] == line
