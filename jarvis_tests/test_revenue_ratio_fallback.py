"""CA N fallback read from the denominators of the Bilan ratio formulas. Fake LLM, no network.

1. Fallback: the denominator D of X/D*100 and X/D*365 shared by at least 2 distinct real
   Bilan findings is the CA N; a tie, a single finding or D <= 0 gives no CA N.
2. The growth formula (A-B)/B*100 stays first.
3. The Benchmark task carries the fallback CA N with the same fixed sentence.
"""

import pytest
from agents.findings import FICTITIOUS_SOURCE_PREFIX, Finding
from agents.revenue import REVENUE_FOUND_INSTRUCTION, find_revenue_n, revenue_notice
from test_revenue_for_benchmark import run_benchmark

# Formulas of the Bilan findings of the last real analysis (no growth finding)
LAST_ANALYSIS_FORMULAS = (
    "116600/5000000*100",
    "67200/5000000*100",
    "1083000/5000000*365",
)
GROWTH_FORMULA = "(4800000-4200000)/4200000*100"
BILAN_SOURCE = "bilan.pdf, compte de résultat N"


def ratio_finding(formule, agent="bilan", source=BILAN_SOURCE, texte="Ratio du bilan."):
    return Finding("bon", texte, source, chiffre="1 %", formule=formule, agent=agent)


def last_analysis_findings():
    return [ratio_finding(formule, texte=f"Ratio {i}.")
            for i, formule in enumerate(LAST_ANALYSIS_FORMULAS)]


# --- 1. Fallback --------------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_fallback_finds_the_ca_n_of_the_last_analysis():
    assert find_revenue_n(last_analysis_findings()) == "5000000"


@pytest.mark.unit
@pytest.mark.parametrize(("first", "second"), [
    ("116600 / 5000000 * 100", "1083000 / 5000000 * 365"),
    ("116600.5/5000000*100", "67200/5000000.0*100"),
])
def test_the_fallback_tolerates_spaces_and_decimals(first, second):
    findings = [ratio_finding(first, texte="A."), ratio_finding(second, texte="B.")]
    assert find_revenue_n(findings) == "5000000"


@pytest.mark.unit
def test_the_most_frequent_denominator_wins():
    findings = [*last_analysis_findings(),
                ratio_finding("10/400*100", texte="X."), ratio_finding("20/400*100", texte="Y.")]
    assert find_revenue_n(findings) == "5000000"


@pytest.mark.unit
def test_a_tie_between_denominators_gives_no_ca_n():
    findings = [ratio_finding("116600/5000000*100", texte="A."),
                ratio_finding("67200/5000000*100", texte="B."),
                ratio_finding("90000/4200000*100", texte="C."),
                ratio_finding("1083000/4200000*365", texte="D.")]
    assert find_revenue_n(findings) is None


@pytest.mark.unit
def test_two_denominators_seen_once_each_give_no_ca_n():
    findings = [ratio_finding("116600/5000000*100", texte="A."),
                ratio_finding("90000/4200000*100", texte="B.")]
    assert find_revenue_n(findings) is None


@pytest.mark.unit
def test_a_single_ratio_finding_gives_no_ca_n():
    assert find_revenue_n([ratio_finding("116600/5000000*100")]) is None


@pytest.mark.unit
def test_the_same_finding_twice_counts_once():
    finding = ratio_finding("116600/5000000*100")
    assert find_revenue_n([finding, finding]) is None


@pytest.mark.unit
def test_a_zero_denominator_gives_no_ca_n():
    findings = [ratio_finding("116600/0*100", texte="A."), ratio_finding("67200/0.0*100", texte="B.")]
    assert find_revenue_n(findings) is None


@pytest.mark.unit
@pytest.mark.parametrize("formule", [
    "116600/5000000*50",        # neither * 100 nor * 365
    "116600/5000000",           # no factor
    "(116600)/5000000*100",     # not the X/D form
    "-116600/5000000*100",      # signed number
])
def test_other_formulas_are_not_ratio_formulas(formule):
    findings = [ratio_finding(formule, texte="A."), ratio_finding(formule, texte="B.")]
    assert find_revenue_n(findings) is None


# --- 2. Priority and filtering ------------------------------------------------------------------------


@pytest.mark.unit
def test_the_growth_formula_comes_before_the_fallback():
    findings = [*last_analysis_findings(), ratio_finding(GROWTH_FORMULA, texte="Croissance.")]
    assert find_revenue_n(findings) == "4800000"


@pytest.mark.unit
def test_fictitious_bilan_findings_are_ignored_by_the_fallback():
    fictitious = [ratio_finding(formule, texte=f"Fictif {i}.",
                                source=FICTITIOUS_SOURCE_PREFIX + "bilan fictif")
                  for i, formule in enumerate(LAST_ANALYSIS_FORMULAS)]
    assert find_revenue_n(fictitious) is None
    assert find_revenue_n([*fictitious, ratio_finding("67200/5000000*100")]) is None


@pytest.mark.unit
def test_findings_of_another_agent_are_ignored_by_the_fallback():
    other = [ratio_finding(formule, agent="interne", texte=f"Interne {i}.")
             for i, formule in enumerate(LAST_ANALYSIS_FORMULAS)]
    assert find_revenue_n(other) is None
    assert find_revenue_n([*other, ratio_finding("67200/5000000*100")]) is None


# --- 3. Benchmark task --------------------------------------------------------------------------------


@pytest.mark.integration
def test_the_benchmark_task_carries_the_fallback_ca_n_with_the_same_sentence():
    tool, task = run_benchmark(last_analysis_findings())
    assert "<ca_n_bilan>\n5000000\n</ca_n_bilan>" in task
    assert revenue_notice("5000000") in task
    assert REVENUE_FOUND_INSTRUCTION in task
    assert tool.revenue_missing is False
