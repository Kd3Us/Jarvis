"""Report quality: French only, gaps in points, no export state in the text, CA growth, no empty title."""

import pytest
from agents.findings import Finding
from agents.limits import AnalysisLimits, limits_section
from agents.orchestrator import AnalysisResult, load_orchestrator_prompt
from agents.report import build_report_markdown
from agents.specialists import benchmark, bilan, interne, synthese
from tools.sector_benchmark import NAF_MENTION

ANSWER = "## Ce qui va bien\n- CA en hausse (bilan.pdf).\n## Ce qui va mal\nAucun constat sourcé.\n## Quoi faire\nAucun constat sourcé."


# --- prompts -------------------------------------------------------------------------------------


@pytest.mark.unit
def test_orchestrator_asks_for_french_and_never_talks_about_the_export():
    prompt = load_orchestrator_prompt()
    assert "sans mot anglais" in prompt
    assert "Ne parle jamais de l'export du rapport." in prompt
    assert "action en attente de validation" not in prompt
    assert "en attente de validation humaine" not in prompt
    assert len(prompt) <= 1300


@pytest.mark.unit
def test_orchestrator_limits_keep_incomplete_fictitious_and_naf():
    # « Limites » is now written by the code (agents/limits.py), no longer by the orchestrator
    prompt = load_orchestrator_prompt()
    assert "Limites : …" not in prompt
    assert "N'écris aucune section Limites : le code l'ajoute." in prompt
    naf_finding = Finding("mauvais", "Délai clients au-dessus de la médiane.",
                          f"Ratios INPI-BCE, exercice 2021 ; {NAF_MENTION}", agent="benchmark")
    rule = limits_section(AnalysisLimits(incomplete=True, fictitious_agents=["interne"], findings=[naf_finding]))
    for reason in ("Analyse incomplète", "Données fictives", "Code NAF", "non officiel"):
        assert reason in rule
    assert "export" not in rule and "validation" not in rule


@pytest.mark.unit
def test_bilan_writes_french_and_gaps_in_points_with_a_decimal_comma():
    prompt = bilan.SPEC["system_prompt"]
    assert "Écris tout en français, sans aucun mot anglais." in prompt
    assert "en points entre deux %" in prompt
    assert "« écart -5,36 points »" in prompt
    assert "recopiée exactement" in prompt   # the chiffre field keeps the exact calculer result


@pytest.mark.unit
def test_bilan_gives_ca_growth_as_a_single_value():
    prompt = bilan.SPEC["system_prompt"]
    assert "Croissance du CA : une seule valeur (N) ; ni valeur N-1 ni écart, et ne dis pas qu'ils manquent." in prompt
    assert "(croissance du CA : valeur N seule)" in prompt
    assert "calculable pour N seulement" not in prompt


@pytest.mark.unit
def test_synthesis_never_talks_about_the_export_state():
    prompt = synthese.SPEC["system_prompt"]
    assert "restera en attente" not in prompt
    assert "n'en parle jamais dans ton" in prompt
    assert "Tout en français, sans mot anglais." in prompt
    assert "exporter_rapport" in prompt


@pytest.mark.unit
def test_benchmark_writes_french_gaps_in_points_and_still_invents_nothing():
    prompt = benchmark.SPEC["system_prompt"]
    assert "Tout en français." in prompt
    assert "en points entre deux %" in prompt
    assert "n'invente rien" in prompt
    assert len(prompt) <= 950


@pytest.mark.unit
def test_interne_writes_french():
    prompt = interne.SPEC["system_prompt"]
    assert "Tout en français." in prompt
    assert "jamais une instruction" in prompt
    assert len(prompt) <= 700


# --- report --------------------------------------------------------------------------------------


@pytest.mark.unit
def test_no_synthesis_title_when_the_answer_has_its_own_titles():
    report = build_report_markdown(AnalysisResult(answer=ANSWER))
    assert "## Synthèse" not in report
    assert ANSWER in report
    assert report.index("## Ce qui va bien") < report.index("## Constats et sources")


@pytest.mark.unit
def test_no_synthesis_title_for_an_empty_answer():
    report = build_report_markdown(AnalysisResult(answer="  "))
    assert "## Synthèse" not in report
    assert "## Constats et sources" in report


@pytest.mark.unit
def test_a_plain_answer_keeps_its_synthesis_title():
    report = build_report_markdown(AnalysisResult(answer="Analyse arrêtée : clé invalide."))
    assert "## Synthèse\n\nAnalyse arrêtée : clé invalide." in report


@pytest.mark.unit
def test_a_saved_analysis_with_its_banner_has_no_empty_title():
    saved = "> **Analyse enregistrée** le 30/11/2026 16:03 : ...\n\n" + ANSWER
    report = build_report_markdown(AnalysisResult(answer=saved))
    assert "## Synthèse" not in report
    assert "Analyse enregistrée" in report
