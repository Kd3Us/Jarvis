"""DAT-14: « bon » or « mauvais », « hausse » or « baisse »: the code has the last word on a computed indicator.

The code computed the figure, but accepted the side and the words of the model: « bon », « hausse de 5 points »
passed for a gross margin of 20 % after 25 %. The table of the Bilan prompt gives a favourable direction to eleven
indicators; with the rules of the screen (``SCREEN_RULES``), a finding of the Bilan that contradicts it is replaced by
the sentence of the code. A right finding keeps the words of the model. The benchmark of the models (QUA-07) does not
correct them: it counts the mistakes.

Demo balance sheet (Sorvenac, balance_sheet_demo.json). Fake model, no network. Written before the implementation.
"""

from __future__ import annotations

import json
import logging
from dataclasses import replace

import pytest
from agents.evidence import SOURCED
from agents.finding_rules import DIRECTIONS, FAVORABLE, FindingRules, judged_items
from agents.indicator_findings import indicator_findings_builder
from indicators.registry import REGISTRY
from rag_fakes import fake_embed
from test_agents_orchestrator import FINAL_ANSWER, record, text, tool_call, tool_results
from test_bilan_normalized import changed, missing
from test_end_to_end_integration import agents_llm
from test_finding_rules import (
    COGS_LINE,
    CURRENT,
    CURRENT_ASSETS_LINE,
    DEMO_ITEMS,
    FIXTURES,
    GROSS,
    GROWTH,
    NET,
    RECEIVABLES,
    REVENUE_LINE,
    analyse,
    item,
    of,
    prompt_rows,
)
from tools import rag

from model_benchmark import tasks

NET_LINE = "income_statement.net_income"
QUICK = "liquidity.quick_ratio"
WORKING_CAPITAL = "liquidity.working_capital"
DEBT = "solvency.financial_debt_to_equity"
EQUITY = "solvency.equity_ratio_pct"
INVENTORY = "efficiency.inventory_days"
PAYABLES = "efficiency.payables_days"

# What the code says of the demo company: the six required indicators, then the five others the table judges
SENTENCES = {
    **{indicator_id: (kind, texte) for indicator_id, kind, texte in DEMO_ITEMS},
    QUICK: ("mauvais", (
        "Le ratio de liquidité réduite est de 1,06 cette année, contre 1,28 l'année précédente : baisse de 0,22.")),
    WORKING_CAPITAL: ("mauvais", (
        "Le fonds de roulement est de 395 500 € cette année, contre 454 000 € l'année précédente : baisse de 58 500 €.")),
    DEBT: ("mauvais", (
        "La dette financière rapportée aux capitaux propres est de 1,33 cette année, contre 0,32 l'année précédente : "
        "hausse de 1,01.")),
    EQUITY: ("mauvais", (
        "L'autonomie financière est de 25,78 % cette année, contre 40,86 % l'année précédente : baisse de 15,08 points.")),
    INVENTORY: ("bon", (
        "Les stocks représentent 19,01 jours d'achats consommés cette année, contre 21,09 jours l'année précédente : "
        "baisse de 2,08 jours.")),
}
OPPOSITE = {"bon": "mauvais", "mauvais": "bon"}
NONE = frozenset()


@pytest.fixture
def demo():
    return json.loads((FIXTURES / "balance_sheet_demo.json").read_text(encoding="utf-8"))


def judged(sheet, *items, blocked=NONE):
    return [(i["type"], i["texte"]) for i in judged_items(list(items), sheet, blocked)]


# --- 1. the table --------------------------------------------------------------------------------------------


@pytest.mark.contract
def test_every_indicator_the_prompt_judges_has_the_same_direction_in_the_code():
    rows = prompt_rows("balance_sheet_indicators.md")
    assert set(rows) == set(REGISTRY)
    words = {"hausse": 1, "positive": 1, "baisse": -1}
    assert DIRECTIONS == {name: words[row[0]] for name, row in rows.items() if row[0] in words}
    assert set(REGISTRY) - set(DIRECTIONS) == {PAYABLES}   # « à commenter sans juger »
    assert FAVORABLE.items() <= DIRECTIONS.items()
    assert set(SENTENCES) == set(DIRECTIONS)


# --- 2. the side ---------------------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("indicator_id", list(SENTENCES))
def test_a_finding_on_the_wrong_side_is_replaced_by_the_one_of_the_code(demo, indicator_id):
    side, sentence = SENTENCES[indicator_id]
    assert judged(demo, item(OPPOSITE[side], indicator_id, "Phrase du modèle.")) == [(side, sentence)]


@pytest.mark.unit
@pytest.mark.parametrize("indicator_id", list(SENTENCES))
def test_a_finding_on_the_right_side_keeps_the_words_of_the_model(demo, indicator_id):
    side, sentence = SENTENCES[indicator_id]
    said = item(side, indicator_id, "Phrase du modèle.")
    copied = item(side, indicator_id, sentence)
    assert judged_items([said, copied], demo, NONE) == [said, copied]


@pytest.mark.unit
def test_a_ratio_that_improves_under_the_risk_threshold_stays_bad(demo):
    low = changed(changed(demo, CURRENT_ASSETS_LINE, "n", 1_300_000), CURRENT_ASSETS_LINE, "n_minus_1", 500_000)
    [(side, sentence)] = judged(low, item("bon", CURRENT, "La liquidité s'améliore."))
    assert side == "mauvais" and sentence.endswith(", sous le seuil de risque.")


@pytest.fixture
def loss(demo):
    """A loss of 1 % of the sales, after 4 %: the margin rises by 3 points."""
    return changed(changed(demo, NET_LINE, "n", -72_000), NET_LINE, "n_minus_1", -240_000)


@pytest.mark.unit
def test_a_loss_that_shrinks_can_still_be_called_bad(loss):
    """The table only looks at the evolution. The model may be more severe than the table on a loss, never less."""
    severe, kind = item("mauvais", NET, "L'entreprise perd encore de l'argent."), item("bon", NET, "La perte se réduit.")
    assert judged_items([severe], loss, NONE) == [severe]
    assert judged_items([kind], loss, NONE) == [kind]
    deeper = changed(loss, NET_LINE, "n", -360_000)
    assert judged(deeper, kind)[0][0] == "mauvais"
    balanced = changed(loss, NET_LINE, "n", 0)   # no loss any more: the table decides
    assert judged(balanced, severe)[0][0] == "bon"


@pytest.mark.unit
def test_the_year_before_takes_the_side_of_the_indicator(demo):
    """Alone, « bon » for the 25 % of the year before hid the fall. The sentence of the code gives both years, once."""
    before = {**item("bon", GROSS, "La marge brute était de 25 %."), "period": "n_minus_1"}
    assert judged(demo, before) == [SENTENCES[GROSS]]
    assert judged(demo, before, item("bon", GROSS, "La marge brute est de 20 %.")) == [SENTENCES[GROSS]]
    last_year = "La marge brute était de 25 %, en hausse de 5 points sur l'année d'avant."   # nothing to check it with
    right = [{**before, "type": "mauvais", "texte": last_year}, item("mauvais", GROSS, "La marge brute est de 20 %.")]
    assert judged_items(right, demo, NONE) == right


@pytest.mark.unit
def test_a_stable_figure_is_not_a_weak_point(demo):
    same = demo
    for line in (REVENUE_LINE, COGS_LINE):
        section, name = line.split(".")
        same[section][name]["n"] = dict(same[section][name]["n_minus_1"])
    stable = ("bon", "Le taux de marge brute est de 25,00 % cette année, contre 25,00 % l'année précédente : stable.")
    assert judged(same, item("mauvais", GROSS)) == [stable]
    for said in ("La marge brute est stable à 25 %.", "La marge brute reste à 25 % : baisse de 0,00 point."):
        assert judged(same, item("bon", GROSS, said)) == [("bon", said)]


# --- 3. the direction ----------------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("words", [
    "hausse de 5,00 points", "hausse de 5 points", "en hausse de 5 points", "une augmentation de 5,0 points",
    "elle progresse de 5 points", "elle gagne 5 points", "elle augmente de 5 points", "progression de 5 pts",
    "Hausse de +5 points", "hausse d'environ 5 points", "une hausse de près de 5 points", "elle s'améliore de 5,00 points",
    "elle remonte de 5 points", "elle croît de 5 points", "une hausse sensible de 5,00 points", "+5,00 points",
    "une évolution de +5,00 points", "elle est en hausse (5,00 points)", "5,00 points de plus", "hausse de **5,00 points**",
    "hausse de\n5,00 points", "hausse de 5 %", "elle a monté de 5 points",
])
def test_a_fall_written_as_a_rise_is_replaced(demo, words):
    said = f"Le taux de marge brute est de 20,00 % cette année, contre 25,00 % l'année précédente : {words}."
    assert judged(demo, item("mauvais", GROSS, said)) == [SENTENCES[GROSS]]


@pytest.mark.unit
@pytest.mark.parametrize("words", [
    "baisse de 5 points", "elle diminue de 5 points", "un recul de 5 points", "elle perd 5 points", "une perte de 5 points",
    "un repli de 5 points", "elle chute de 5 points", "elle se dégrade de 5 points", "elle se réduit de 5 points",
    "une réduction de 5 points", "elle se contracte de 5 points", "-5 points", "5 points de moins",
])
def test_a_rise_written_as_a_fall_is_replaced(demo, words):
    better = changed(demo, COGS_LINE, "n", 5_040_000)
    own = "Le taux de marge brute est de 30,00 % cette année, contre 25,00 % l'année précédente : hausse de 5,00 points."
    assert judged(better, item("bon", GROSS, f"Le taux de marge brute est de 30 %, contre 25 % : {words}.")) == [("bon", own)]


@pytest.mark.unit
def test_only_the_words_next_to_the_figure_are_read(demo):
    """Never the whole text before each number: a long text would take a time that grows with its square (UX-05)."""
    far = item("mauvais", GROSS, f"La marge brute : hausse de{' ' * 100}5 points.")
    assert judged_items([far], demo, NONE) == [far]


@pytest.mark.unit
@pytest.mark.parametrize(("indicator_id", "said"), [
    (RECEIVABLES, "Les créances clients représentent 80,54 jours, contre 40,75 : baisse de 39,79 jours."),
    (RECEIVABLES, "Les créances clients représentent 80 jours, contre 41 : baisse de 40 jours."),   # rounded
    (RECEIVABLES, "Les créances clients s'améliorent de 39,79 jours."),   # better: fewer days
    (RECEIVABLES, "Les créances clients se réduisent de 39,79 jours."),
    (GROWTH, "Le chiffre d'affaires recule de 20 % cette année."),
    (GROWTH, "Le chiffre d'affaires : -20,00 % cette année."),
    (WORKING_CAPITAL, "Le fonds de roulement est de 395 500 €, soit une augmentation de 58 500 €."),
    (DEBT, "La dette rapportée aux capitaux propres est de 1,33, en diminution de 1,01."),
    (QUICK, "Le ratio de liquidité réduite est de 1,06, contre 1,28 : hausse de 0,22 point."),
    (QUICK, "Le ratio de liquidité réduite progresse de 0,22."),   # « réduite » is in its name: not a fall
    (WORKING_CAPITAL, "Le fonds de roulement est de 395 500 €, contre 454 000 € : +58 500 €."),
    (CURRENT, "Pour 1 € de dettes à court terme, l'entreprise a 1,26 €, contre 1,65 € : elle gagne 0,39 €."),
    (INVENTORY, "Les stocks représentent 19,01 jours d'achats : hausse de 2,08 jours."),
])
def test_the_direction_is_checked_for_every_unit(demo, indicator_id, said):
    side, sentence = SENTENCES[indicator_id]
    assert judged(demo, item(side, indicator_id, said)) == [(side, sentence)]


@pytest.mark.unit
@pytest.mark.parametrize("said", [
    "Le taux de marge brute perd 5 points : 20 % cette année, contre 25 % l'année précédente.",
    "Malgré des ventes en hausse de 20 %, la marge brute baisse de 5 points.",   # another figure goes up
    "La marge brute baisse de 5 points, après une hausse de 5 jours des stocks.",   # another unit
    "Avec des achats en hausse de 5 %, la marge brute est inférieure de 5 points à celle de l'année précédente.",
    "La marge brute est en baisse : -5 points.",
    "La marge brute est en baisse de -5 points.",
    "La marge brute se dégrade de 5 points.",
    "La marge brute connaît une baisse progressive de 5 points.",
    "La marge brute a baissé très progressivement de 5 points.",
    "La marge brute ne progresse pas de 5 points, elle les perd.",
    "La marge brute passe de 25 % à 20 %, soit 5 points de moins.",
    "Après une hausse de 5 points l'année d'avant, la marge brute perd 5 points.",   # both words, two years
    "Une hausse des achats fait baisser la marge brute de 5 points.",
    "Le recul de la marge brute est de 5 points, la hausse des ventes de 20 %.",
])
def test_a_right_sentence_is_never_touched(demo, said):
    finding = item("mauvais", GROSS, said)
    assert judged_items([finding], demo, NONE) == [finding]


@pytest.mark.unit
@pytest.mark.parametrize(("indicator_id", "said"), [
    (RECEIVABLES, "Les créances clients gagnent 39,79 jours de chiffre d'affaires."),
    (RECEIVABLES, "Les créances clients ont doublé : +39,79 jours."),
    (INVENTORY, "Les stocks tournent plus vite, soit un gain de 2,08 jours."),   # to gain days is to lose some
    (RECEIVABLES, "Les créances clients se dégradent de 39,79 jours."),          # worse: more days
])
def test_with_days_better_means_less(demo, indicator_id, said):
    finding = item(SENTENCES[indicator_id][0], indicator_id, said)
    assert judged_items([finding], demo, NONE) == [finding]


@pytest.mark.unit
def test_with_a_loss_the_words_are_read_the_other_way(loss):
    """« La perte diminue de 3 points » is a margin that rises by 3 points: right. « Baisse de 3 points » alone is not."""
    for side, said in (("bon", "La perte nette diminue de 3,00 points, à 1 % des ventes."),
                       ("mauvais", "Le déficit recule de 3 points, mais il reste 1 % de perte.")):
        assert judged_items([item(side, NET, said)], loss, NONE) == [item(side, NET, said)]
    wrong = "La marge nette est de -1,00 % cette année, contre -4,00 % l'année précédente : baisse de 3,00 points."
    own = wrong.replace("baisse", "hausse")
    assert judged(loss, item("bon", NET, wrong)) == [("bon", own)]
    assert judged(loss, item("mauvais", NET, wrong)) == [("mauvais", own)]   # its side is accepted, not its words
    balanced = changed(changed(loss, NET_LINE, "n", 0), NET_LINE, "n_minus_1", -180_000)
    over = item("bon", NET, "Après une perte de 3 % des ventes, la marge nette revient à zéro.")
    assert judged_items([over], balanced, NONE) == [over]


@pytest.mark.unit
def test_the_name_of_an_indicator_says_nothing_of_its_direction(demo):
    """« Liquidité réduite » is the liquidity without the stocks: it can rise."""
    better = changed(demo, CURRENT_ASSETS_LINE, "n", 9_000_000)
    for said in ("Le ratio de liquidité réduite progresse de 4,33.", "La liquidité réduite (+4,33) s'améliore."):
        assert judged_items([item("bon", QUICK, said)], better, NONE) == [item("bon", QUICK, said)]


@pytest.mark.unit
def test_a_level_with_a_sign_is_not_an_evolution(loss):
    """-3 % after -6 %, or +3 % after +6 %: « 3 % » is the margin of this year, as large as its evolution."""
    for sign, side, this_year, last_year in (("-", "bon", -216_000, -360_000), ("+", "mauvais", 216_000, 360_000)):
        same_size = changed(changed(loss, NET_LINE, "n", this_year), NET_LINE, "n_minus_1", last_year)
        said = item(side, NET, f"La marge nette est de {sign}3,00 % cette année, contre {sign}6,00 % l'année précédente.")
        assert judged_items([said], same_size, NONE) == [said]


@pytest.mark.unit
def test_a_fall_of_the_sales_is_read_with_its_sign(demo):
    fall = changed(demo, REVENUE_LINE, "n", 5_700_000)
    for right in ("Le chiffre d'affaires affiche une progression de -5,00 % cette année.",
                  "Le chiffre d'affaires affiche une croissance négative de 5,00 % cette année.",
                  "Le chiffre d'affaires affiche une progression négative de 5,00 % cette année.",
                  "La croissance recule de 5,00 % cette année.", "La croissance ralentit de 5,00 % cette année."):
        assert judged_items([item("mauvais", GROWTH, right)], fall, NONE) == [item("mauvais", GROWTH, right)]
    for wrong in ("Le chiffre d'affaires affiche une croissance de 5,00 % cette année.",
                  "Malgré la perte de deux clients, les ventes progressent de 5 %.", "Les ventes : +5,00 % cette année."):
        assert judged(fall, item("mauvais", GROWTH, wrong)) == [
            ("mauvais", "Le chiffre d'affaires recule de 5,00 % cette année.")]


# --- 4. what the code cannot judge ---------------------------------------------------------------------------


@pytest.mark.unit
def test_what_the_code_cannot_judge_stays_as_it_is(demo):
    without_last_year = missing(demo, COGS_LINE, "n_minus_1")
    kept = [
        (without_last_year, item("bon", GROSS, "La marge brute est de 20 %.")),          # nothing to compare with
        (demo, item("bon", PAYABLES, "Les dettes fournisseurs représentent 41,15 jours.")),   # no favourable direction
        (demo, item("action", GROSS, "Revoir les remises.")),                                # an action has no side
        (demo, {"type": "action", "texte": "Relancer les clients."}),
    ]
    for sheet, finding in kept:
        assert judged_items([finding], sheet, NONE) == [finding]
    # a line at fault (DAT-02) is read by no indicator: the refusal of the builder stays the answer
    assert judged_items([item("bon", GROSS)], demo, frozenset({(COGS_LINE, "n")})) == [item("bon", GROSS)]


# --- 5. in an analysis ---------------------------------------------------------------------------------------


WRONG = "Le taux de marge brute est de 20,00 % cette année, contre 25,00 % l'année précédente : hausse de 5,00 points."


@pytest.mark.integration
def test_in_an_analysis_the_correction_costs_no_call_and_has_its_sources(demo, caplog):
    with caplog.at_level(logging.INFO, logger="agents.finding_rules"):
        result, llm = analyse(demo, bilan=[record(item("bon", GROSS, WRONG),
                                                  item("bon", GROWTH, "Les ventes progressent de 20,00 %.")),
                                           text("Fini.")])
    [gross] = of(result, GROSS)
    assert (gross.type, gross.texte, gross.agent, gross.origin) == ("mauvais", SENTENCES[GROSS][1], "bilan", "computed")
    assert {number["status"] for f in result.findings for number in f.text_numbers} == {SOURCED}
    assert [f.texte for f in of(result, GROWTH)] == ["Les ventes progressent de 20,00 %."]
    assert len(llm.calls_of("bilan")) == 1
    [line] = [r.getMessage() for r in caplog.records if r.getMessage().startswith("finding_corrected")]
    assert GROSS in line and "side" in line and "20,00" not in line


@pytest.mark.integration
def test_a_corrected_finding_leaves_one_side_and_every_required_indicator(demo):
    """Corrected alone, this year had « mauvais » next to « bon » for the year before: two sides, and the indicators that
    the code adds were all refused."""
    before = {**item("bon", GROSS, "Le taux de marge brute était de 25,00 %."), "period": "n_minus_1"}
    result, _llm = analyse(demo, bilan=[record(before, item("bon", GROSS, WRONG)), text("Fini.")])
    assert [(f.type, f.texte) for f in of(result, GROSS)] == [SENTENCES[GROSS]]
    assert {f.indicator_id for f in result.findings} == set(FAVORABLE)


def corrected_builder(sheet, recorded):
    """The builder of the Bilan, as the analysis of the application makes it."""
    return indicator_findings_builder(sheet, NONE, recorded, lambda items: judged_items(items, sheet, NONE, recorded))


@pytest.mark.unit
def test_two_sides_are_still_refused_and_a_correction_counts_as_recorded(demo, loss):
    recorded = []
    build = corrected_builder(demo, recorded)
    with pytest.raises(ValueError, match="à la fois"):   # in one batch, the model has to choose
        build([item("bon", GROSS, WRONG), item("mauvais", GROSS)], "bilan")
    recorded += build([item("bon", GROSS, WRONG)], "bilan")
    assert [(f.type, f.texte) for f in recorded] == [SENTENCES[GROSS]]
    assert build([item("bon", GROSS, WRONG)], "bilan") == []   # the same mistake again: no second finding
    recorded += build([item("action", CURRENT)], "synthese")   # an action is not a finding on the side
    assert [f.type for f in build([item("bon", CURRENT)], "bilan")] == ["mauvais"]
    # « mauvais » accepted for a loss that shrinks, then « bon »: both can be said, not both on the screen
    recorded = []
    build = corrected_builder(loss, recorded)
    recorded += build([item("mauvais", NET)], "bilan")
    with pytest.raises(ValueError, match="à la fois"):
        build([item("bon", NET)], "bilan")


@pytest.mark.integration
def test_an_agent_called_again_that_repeats_its_mistake_keeps_its_new_findings(demo):
    calls = [tool_call("agent_bilan", call_id=call, mission="m") for call in ("o1", "o2")]
    wrong, new = item("bon", GROSS, WRONG), item("mauvais", EQUITY, "L'autonomie financière est de 25,78 %.")
    result, llm = analyse(demo, orchestrator=[*calls, text(FINAL_ANSWER)],
                          bilan=[record(wrong), record(wrong, new), text("Fini.")])
    assert [(f.type, f.texte) for f in of(result, GROSS)] == [SENTENCES[GROSS]]
    assert [f.texte for f in of(result, EQUITY)] == ["L'autonomie financière est de 25,78 %."]
    assert len(llm.calls_of("bilan")) == 2


@pytest.mark.integration
@pytest.mark.parametrize(("sent", "passed_on"), [
    (item("bon", GROSS, WRONG), ""), (item("mauvais", GROSS, "La marge brute recule."), "Point fort : la marge brute.")])
def test_the_summary_of_an_agent_that_was_corrected_is_not_passed_on(demo, sent, passed_on):
    """The model often writes its summary beside its findings, with the same mistake: the orchestrator would read both."""
    answer = replace(record(sent), text="Point fort : la marge brute.")
    result, llm = analyse(demo, bilan=[answer, text("Fini.")])
    [seen] = tool_results(llm.calls_of("orchestrateur")[1])
    assert seen["reponse"] == passed_on and seen["statut"] == "terminé"
    assert next(f["type"] for f in seen["nouveaux_constats"] if f["indicateur"] == GROSS) == "mauvais"
    assert not result.incomplete


@pytest.mark.integration
def test_the_next_call_of_a_corrected_agent_passes_its_summary_on(demo):
    calls = [tool_call("agent_bilan", call_id=call, mission="m") for call in ("o1", "o2")]
    first = replace(record(item("bon", GROSS, WRONG)), text="Point fort : la marge brute.")
    second = replace(record(item("mauvais", EQUITY, "Moins de capitaux propres.")), text="Point faible : l'autonomie.")
    _result, llm = analyse(demo, orchestrator=[*calls, text(FINAL_ANSWER)], bilan=[first, second, text("Fini.")])
    seen = [answer["reponse"] for answer in tool_results(llm.calls_of("orchestrateur")[-1])]
    assert seen == ["", "Point faible : l'autonomie."]


@pytest.mark.integration
def test_a_wrong_direction_is_corrected_in_an_analysis_too(demo, caplog):
    with caplog.at_level(logging.INFO, logger="agents.finding_rules"):
        result, _llm = analyse(demo, bilan=[record(item("mauvais", GROSS, WRONG)), text("Fini.")])
    assert [(f.type, f.texte) for f in of(result, GROSS)] == [SENTENCES[GROSS]]
    assert "direction" in caplog.text


@pytest.mark.integration
@pytest.mark.parametrize("rules", [None, FindingRules(action_agents=("synthese",))])
def test_without_the_rule_the_findings_are_those_of_the_model(demo, rules):
    result, _llm = analyse(demo, rules=rules, bilan=[record(item("bon", GROSS, WRONG)), text("Fini.")])
    assert [(f.type, f.texte) for f in result.findings] == [("bon", WRONG)]


@pytest.mark.integration
def test_the_benchmark_of_the_models_still_counts_a_wrong_side(monkeypatch):
    """QUA-07 measures the model alone: corrected, every model would get all its sides right."""
    monkeypatch.setattr(rag, "get_rechercher_rag_tool", lambda: rag.build_rechercher_rag_tool(embed=fake_embed))
    llm = agents_llm(bilan=[record(item("bon", GROSS, WRONG))])
    assert tasks.workflow(lambda _role: llm)["reasoning"]["wrong_side"] == [GROSS]


@pytest.mark.integration
def test_without_a_balance_sheet_read_by_the_code_nothing_is_judged():
    v1 = {"type": "bon", "texte": WRONG, "source": "bilan.pdf"}
    result, _llm = analyse(None, bilan=[record(v1), text("Fini.")])
    assert [(f.type, f.texte) for f in result.findings] == [("bon", WRONG)]
