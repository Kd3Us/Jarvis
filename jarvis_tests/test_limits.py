"""« Limites » written by the code, a single « Données fictives » mention in the report. Fake LLM, no network.

1. limits_sentences / limits_section: fixed sentences, fixed order, fictitious last, nothing -> no section.
2. drop_model_limits: a « Limites » block of the model is removed.
3. run_analysis: the section reflects the real state (incomplete, silent agents, no CA N, NAF, year).
4. Report: one « Données fictives » sentence (in Limites), the badge of each fictitious finding kept.
"""

import pytest
from agents.completion import FINDINGS_MISSING
from agents.findings import Finding
from agents.limits import (
    INCOMPLETE_LINE,
    LIMITS_TITLE,
    NAF_LINE,
    NO_SYNTHESIS_LINE,
    REVENUE_MISSING_LINE,
    AnalysisLimits,
    add_limits,
    drop_model_limits,
    fictitious_line,
    limits_section,
    limits_sentences,
    partial_agent_line,
)
from agents.orchestrator import REVENUE_N_KEY, load_orchestrator_prompt, run_analysis
from agents.report import build_report_markdown
from test_agents_orchestrator import (
    BAD_MARGIN,
    GOOD_REVENUE,
    RoutedFakeLLM,
    rate_limit_error,
    record,
    spec,
    text,
    tool_call,
)
from tools.sector_benchmark import NAF_MENTION

ANSWER = "## Ce qui va bien\n- CA en hausse (bilan.pdf).\n## Ce qui va mal\nAucun constat sourcé.\n## Quoi faire\nAucun constat sourcé."
SECTOR_SOURCE = ("Ratios INPI-BCE par secteur, data.economie.gouv.fr, classe NAF 4669, exercice 2021, "
                 f"CA 2M-10M, 12 entreprises ; {NAF_MENTION}")
GROWTH = {"type": "bon", "texte": "Croissance du CA de 19,05 %, hausse.", "source": "bilan.pdf, compte de résultat N",
          "chiffre": "19.05 %", "formule": "(5000000-4200000)/4200000*100"}
SECTOR = {"type": "mauvais", "texte": "Délai clients au-dessus de la médiane du secteur.", "source": SECTOR_SOURCE}

FICTIVE = {**spec("interne"), "donnees_fictives": True}
REAL = spec("bilan")
BENCHMARK = {**spec("benchmark"), REVENUE_N_KEY: True}


def benchmark_finding(source=SECTOR_SOURCE):
    return Finding("mauvais", "Délai clients au-dessus de la médiane.", source, agent="benchmark")


# --- 1. sentences ------------------------------------------------------------------------------------


@pytest.mark.unit
def test_nothing_to_say_means_no_section():
    assert limits_sentences(AnalysisLimits()) == []
    assert limits_section(AnalysisLimits()) == ""


@pytest.mark.unit
def test_every_sentence_in_a_fixed_order_with_the_fictitious_one_last():
    limits = AnalysisLimits(incomplete=True, silent_agents=["interne"], revenue_missing=True,
                            synthesis_impossible=True, fictitious_agents=["interne"],
                            findings=[benchmark_finding()])
    assert limits_sentences(limits) == [
        INCOMPLETE_LINE,
        "Agents appelés sans constat enregistré : interne.",
        REVENUE_MISSING_LINE,
        NO_SYNTHESIS_LINE,
        NAF_LINE,
        "Ratios sectoriels de l'exercice 2021 (le plus récent retenu dans la source) : comparaison indicative.",
        fictitious_line(["interne"]),
    ]


@pytest.mark.unit
def test_the_section_has_a_title_and_one_sentence_per_paragraph_without_bullets():
    section = limits_section(AnalysisLimits(incomplete=True, fictitious_agents=["interne"]))
    assert section == f"{LIMITS_TITLE}\n\n{INCOMPLETE_LINE}\n\n{fictitious_line(['interne'])}"
    assert section.splitlines()[-1].startswith("Données fictives :")
    assert "- " not in section


@pytest.mark.unit
def test_naf_and_year_only_come_from_real_benchmark_findings():
    other = Finding("bon", "x", SECTOR_SOURCE, agent="bilan")
    assert limits_sentences(AnalysisLimits(findings=[other])) == []
    no_year = limits_sentences(AnalysisLimits(findings=[benchmark_finding(source=NAF_MENTION)]))
    assert no_year == [NAF_LINE]


@pytest.mark.unit
def test_the_sentences_never_talk_about_the_export():
    limits = AnalysisLimits(incomplete=True, silent_agents=["x"], revenue_missing=True, synthesis_impossible=True,
                            fictitious_agents=["interne"], findings=[benchmark_finding()])
    section = limits_section(limits).lower()
    assert "export" not in section and "validation" not in section


# --- 2. block of the model removed ---------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("model_limits", [
    "Limites : tout a été couvert.",
    "## Limites\nTout a été couvert.",
    "- Limites : tout a été couvert.",
    "**Limites** : tout a été couvert.",
])
def test_a_limits_block_of_the_model_is_removed(model_limits):
    assert drop_model_limits(f"{ANSWER}\n{model_limits}") == ANSWER


@pytest.mark.unit
def test_an_answer_without_limits_is_unchanged():
    assert drop_model_limits(ANSWER) == ANSWER


@pytest.mark.unit
def test_add_limits_replaces_the_block_of_the_model_by_the_code_one():
    answer = add_limits(f"{ANSWER}\nLimites : rien à signaler.", AnalysisLimits(incomplete=True))
    assert answer == f"{ANSWER}\n\n{LIMITS_TITLE}\n\n{INCOMPLETE_LINE}"
    assert add_limits("", AnalysisLimits(incomplete=True)) == f"{LIMITS_TITLE}\n\n{INCOMPLETE_LINE}"
    assert add_limits(ANSWER, AnalysisLimits()) == ANSWER


@pytest.mark.unit
def test_the_orchestrator_prompt_no_longer_asks_for_limits():
    prompt = load_orchestrator_prompt()
    assert "Termine par « Limites" not in prompt
    assert "N'écris aucune section Limites : le code l'ajoute." in prompt
    assert len(prompt) <= 1300


# --- 3. run_analysis ----------------------------------------------------------------------------------


def run(specs, orchestrator, **scripts):
    llm = RoutedFakeLLM(list(specs), orchestrator=orchestrator, **scripts)
    return run_analysis("Analyse", llm, specialists=list(specs))


@pytest.mark.integration
def test_the_code_writes_limits_and_drops_the_model_ones():
    result = run([REAL, FICTIVE], [
        tool_call("agent_bilan", call_id="o1", mission="m"),
        tool_call("agent_interne", call_id="o2", mission="m"),
        text(f"{ANSWER}\nLimites : l'analyse couvre tout, aucune donnée fictive."),
    ], bilan=[record(GOOD_REVENUE)], interne=[record(BAD_MARGIN)])

    assert "l'analyse couvre tout" not in result.answer
    assert result.answer.count(LIMITS_TITLE) == 1
    assert result.answer == f"{ANSWER}\n\n{LIMITS_TITLE}\n\n{fictitious_line(['interne'])}"


@pytest.mark.integration
def test_no_section_when_no_limit_applies():
    result = run([REAL], [tool_call("agent_bilan", mission="m"), text(f"{ANSWER}\nLimites : aucune.")],
                 bilan=[record(GOOD_REVENUE)])
    assert result.answer == ANSWER


@pytest.mark.integration
def test_an_agent_called_without_finding_is_listed():
    # QUA-02: a specialist whose silence is complete (constats_minimum 0) keeps the D20 sentence
    result = run([REAL, {**spec("interne"), "constats_minimum": 0}], [
        tool_call("agent_bilan", call_id="o1", mission="m"),
        tool_call("agent_interne", call_id="o2", mission="m"),
        text(ANSWER),
    ], bilan=[record(GOOD_REVENUE)], interne=[text("Rien trouvé.")])
    silent = next(line for line in result.answer.splitlines() if "sans constat enregistré" in line)
    assert silent == "Agents appelés sans constat enregistré : interne."     # bilan has a finding


@pytest.mark.integration
def test_an_incomplete_analysis_says_so():
    result = run([REAL, spec("interne")], [
        tool_call("agent_bilan", call_id="o1", mission="m"),
        tool_call("agent_interne", call_id="o2", mission="m"),
        text(ANSWER),
    ], bilan=[rate_limit_error()], interne=[record(GOOD_REVENUE), text("i")])
    assert result.incomplete is True
    assert INCOMPLETE_LINE in result.answer
    assert partial_agent_line("bilan", (FINDINGS_MISSING,), "RATE_LIMIT") in result.answer   # QUA-02


@pytest.mark.integration
def test_a_benchmark_without_ca_n_is_explained_once():
    result = run([REAL, BENCHMARK], [
        tool_call("agent_bilan", call_id="o1", mission="m"),
        tool_call("agent_benchmark", call_id="o2", mission="m"),
        text(ANSWER),
    ], bilan=[record(GOOD_REVENUE)], benchmark=[text("Aucune comparaison possible.")])
    assert REVENUE_MISSING_LINE in result.answer
    assert "sans constat enregistré" not in result.answer          # benchmark already explained
    assert NAF_LINE not in result.answer


@pytest.mark.integration
def test_a_benchmark_with_ca_n_gives_naf_and_year_but_no_missing_ca():
    result = run([REAL, BENCHMARK], [
        tool_call("agent_bilan", call_id="o1", mission="m"),
        tool_call("agent_benchmark", call_id="o2", mission="m"),
        text(ANSWER),
    ], bilan=[record(GROWTH)], benchmark=[record(SECTOR)])
    assert REVENUE_MISSING_LINE not in result.answer
    assert NAF_LINE in result.answer
    assert "exercice 2021" in result.answer


@pytest.mark.integration
def test_no_section_is_added_to_an_error_message():
    result = run([FICTIVE], [tool_call("agent_interne", mission="m"), rate_limit_error()],
                 interne=[record(BAD_MARGIN)])
    assert result.error_code == "RATE_LIMIT"
    assert LIMITS_TITLE not in result.answer


# --- 4. report ------------------------------------------------------------------------------------------


@pytest.mark.integration
def test_the_report_has_a_single_fictitious_mention_and_keeps_the_badges():
    result = run([REAL, FICTIVE], [
        tool_call("agent_bilan", call_id="o1", mission="m"),
        tool_call("agent_interne", call_id="o2", mission="m"),
        text(ANSWER),
    ], bilan=[record(GOOD_REVENUE)], interne=[record(BAD_MARGIN)])
    report = build_report_markdown(result)

    assert report.count("Données fictives :") == 1
    assert "> Données fictives" not in report
    assert report.index("Données fictives :") < report.index("## Constats et sources")
    fictive_line = next(line for line in report.splitlines() if BAD_MARGIN["texte"] in line)
    real_line = next(line for line in report.splitlines() if GOOD_REVENUE["texte"] in line)
    assert "Données FICTIVES (démo)" in fictive_line
    assert "FICTIVES" not in real_line
