"""UX-13 (D69): two defects of a real report, 2026-12-29, both in the actions of the Synthèse.

``DELAY`` and ``TARGET`` are these two actions, word for word. ``DELAY`` gave a formula « × 360 » while the code counts 365 days.
``TARGET`` aimed at the median of the sector, then asked to set this reference aside: no action may aim at it, the comparison stays in
the findings. Written before the code. Fake models, no network. The third defect (the thousands in the PDF) is in
frontend/tests/unit/report-format.test.ts.
"""

from __future__ import annotations

import pytest
import test_end_to_end_integration as end_to_end
from agents.action_rules import (
    SECTOR_REASON,
    YEAR_REASON,
    allowed_actions,
    counts_360_days,
    sector_figures,
    speaks_of_the_sector,
    with_recorded_actions,
)
from agents.agent import RunState, record_findings
from agents.findings import Finding
from agents.orchestrator import AgentTool, compact_result, run_analysis
from agents.sector_comparison import RESERVES, with_reserve, without_reserve
from agents.specialists import synthese
from agents.text_numbers import PERCENT, POINTS
from test_agents_orchestrator import (
    RoutedFakeLLM,
    record,
    spec,
    text,
    tool_call,
    tool_results,
)
from test_api import no_real_client, post  # noqa: F401 - autouse fixture
from test_end_to_end_integration import agents_llm, analysed, v2
from tools.sector_benchmark import (
    CANDIDATE_NAF_MENTION,
    CONVERTED_MENTION,
    NAF_MENTION,
    PICKED_NAF_MENTION,
    SIRENE_NAF_MENTION,
    USER_NAF_MENTION,
    without_code_mention,
)


def action(texte: str, **more) -> dict:
    return {"type": "action", "texte": texte, "source": "constat du Bilan", **more}


DELAY = action(
    "Réduire le délai de règlement des créances clients de 80,54 à 40,75 jours (niveau de l'exercice précédent) : relance systématique "
    "à l'échéance, plafonnement des encours, suivi hebdomadaire de la balance âgée et gel des livraisons au-delà du seuil. Enjeu : "
    "libérer jusqu'à 785 040 euros de trésorerie immobilisée à chiffre d'affaires constant.",
    chiffre="80,54 jours contre 40,75 jours, soit 785 040 € de trésorerie immobilisée",
    formule="Créances clients en jours = Créances clients / Chiffre d'affaires net × 360",
    source="bilan — bilan.pdf, créances clients en jours de chiffre d'affaires (80,54 jours contre 40,75 jours)")
TARGET = action(
    "Fixer un objectif de marge nette au moins égal à la médiane du secteur (3,13 %, exercice 2021) pour sortir du quart le plus faible, "
    "en combinant le redressement de la marge brute, la maîtrise des charges d'exploitation et la baisse des frais financiers liée au "
    "désendettement ; écarter la référence sectorielle tant que le code NAF n'est pas vérifié auprès de Sirene et retenir une marge "
    "brute sectorielle recalculée sur une formule homogène à la nôtre.",
    chiffre="0,44 % contre une médiane de 3,13 %, écart -2,69 points",
    formule="Marge nette = Résultat net / Chiffre d'affaires net",
    source="benchmark — Ratios INPI-BCE par secteur, classe NAF 4639, exercice 2021, marge nette (0,44 % contre une médiane de 3,13 %)")
OWN_TARGET = action("Retrouver au moins la marge nette de l'an dernier (3,15 %) en redressant la marge brute.")
DISCOUNTS = action("Revoir les remises.")
ON_360 = action("Ramener les créances clients à 45 jours (7 200 000 × 45 / 360 = 900 000 €).")


def synthesis(*sent):
    """The Synthèse sends each list of findings in turn, then asks for the export and ends."""
    calls = [record(*constats, call_id=f"f{i}") for i, constats in enumerate(sent)]
    return agents_llm(synthese=[*calls, tool_call("exporter_rapport", format="markdown"), text("Fini.")])


def actions_of(client) -> list[str]:
    return [f["text"] for f in v2(client)["findings"] if f["kind"] == "action"]


def told(llm) -> dict:
    """What the Synthèse reads after its first call."""
    return tool_results(llm.agents.calls_of("synthese")[1])[0]


# --- 1. a year has 365 days -------------------------------------------------------------------------------------


@pytest.mark.integration
def test_an_action_has_no_formula_of_its_own():
    client, view, llm = analysed(agents=synthesis([DELAY]))
    [kept] = [f for f in client.app.state.session.result.findings if f.type == "action"]
    assert (kept.texte, kept.chiffre, kept.formule, kept.source) == (DELAY["texte"], DELAY["chiffre"], "", DELAY["source"])
    assert view["result"]["incomplete"] is False and told(llm) == {"enregistres": 1}
    assert post(client, "/api/analysis/pending/0/approve").status_code == 200
    for route in ("/api/analysis", "/api/analysis?contract=2", "/api/analysis/report", "/api/analysis/saved-file"):
        served = client.get(route).text
        assert "80,54 jours contre 40,75 jours" in served and "360" not in served, route


@pytest.mark.unit
def test_the_formula_written_by_the_code_stays():
    written_by_the_code = Finding(**DISCOUNTS, formule="116600/5000000*100", indicator_id="profitability.operating_margin_pct")
    assert allowed_actions([written_by_the_code], frozenset()) == ([written_by_the_code], "")
    assert written_by_the_code.formule == "116600/5000000*100"


@pytest.mark.unit
@pytest.mark.parametrize("texte", [
    ON_360["texte"],
    "Suivre le délai clients (créances / CA × 360).",
    "Suivre le délai clients : (créances/CA)x360",
    "Suivre le délai clients : créances / CA * 360 = 79,44 jours",
    "Suivre le délai de stock : 360 jours × stocks / achats",
    r"Suivre le délai clients : $\frac{créances}{CA} \times 360$",
    "Suivre les créances divisées par le chiffre d'affaires et multipliées par 360.",
    "Suivre le délai sur une base de 360 jours.",
    "Suivre le délai, calculé sur 360 jours.",
    "Suivre le délai clients (base 360).",
])
def test_a_calculation_on_360_days_is_seen(texte):
    assert counts_360_days(texte)


@pytest.mark.unit
@pytest.mark.parametrize("texte", [
    DELAY["texte"],
    "Suivre le délai clients (créances / CA × 365).",
    "Étaler le remboursement sur 360 jours.",
    "Négocier 12 × 360 € de remise et 4 palettes × 360 cartons.",
    "Commander 1 360 × 2 cartons, puis en répartir 12 / 360 000.",
    "Relancer les **360** clients en retard, puis la base de 360 clients inactifs (base 360 clients).",
    "Négocier un échéancier de 360 jours × 3 fournisseurs et relancer la facture 2026/360 du client.",
])
def test_another_360_is_not(texte):
    assert not counts_360_days(texte)


@pytest.mark.integration
def test_only_the_action_on_360_days_is_to_be_written_again():
    client, view, llm = analysed(agents=synthesis([ON_360, DISCOUNTS], [DELAY]))
    assert actions_of(client) == [DISCOUNTS["texte"], DELAY["texte"]]
    assert view["result"]["incomplete"] is False
    assert told(llm)["enregistres"] == 1 and YEAR_REASON in told(llm)["refus"]


# --- 2. the sector is there to compare: no action aims at it --------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize(("sent", "expected"), [
    (([TARGET, DELAY],), [DELAY["texte"]]),                                            # the agent sends nothing else
    (([TARGET, DELAY], [OWN_TARGET]), [DELAY["texte"], OWN_TARGET["texte"]]),          # it finds another target
    (([TARGET, DELAY], [OWN_TARGET, DELAY]), [DELAY["texte"], OWN_TARGET["texte"]]),   # and sends the other action again
    (([TARGET, DELAY], [TARGET]), [DELAY["texte"]]),                                   # it insists
    (([TARGET], [OWN_TARGET]), [OWN_TARGET["texte"]]),                       # it had nothing else
])
def test_an_action_that_aims_at_the_median_is_never_recorded(sent, expected):
    client, view, _llm = analysed(agents=synthesis(*sent))
    assert actions_of(client) == expected
    assert view["result"]["incomplete"] is False


@pytest.mark.integration
def test_an_action_sent_again_is_not_recorded_twice_without_the_rules_of_the_api_either():
    again = {**DELAY, "source": "bilan, créances clients"}   # a model seldom writes a source twice in the same words
    llm = RoutedFakeLLM([synthese.SPEC], orchestrator=[text("x")], synthese=[
        record(TARGET, DELAY), record(OWN_TARGET, again, call_id="f2"), tool_call("exporter_rapport", format="markdown"), text("Fini.")])
    state = RunState(findings=[Finding("mauvais", "Les créances représentent 80,54 jours.", "bilan.pdf", agent="bilan")])
    AgentTool(synthese.SPEC, llm, state).execute({"mission": "Synthétise"})
    assert [f.texte for f in state.findings[1:]] == [DELAY["texte"], OWN_TARGET["texte"]]


@pytest.mark.integration
def test_the_agent_reads_which_action_is_missing_and_why():
    _client, _view, llm = analysed(agents=synthesis([TARGET, DELAY], [OWN_TARGET]))
    assert told(llm)["enregistres"] == 1
    assert SECTOR_REASON in told(llm)["refus"] and "« Fixer un objectif de marge nette" in told(llm)["refus"]
    assert "ne les renvoie pas" in told(llm)["refus"]
    _client, _view, llm = analysed(agents=synthesis([TARGET], [OWN_TARGET]))
    assert SECTOR_REASON in told(llm)["erreur"] and "ne les renvoie pas" not in told(llm)["erreur"]


@pytest.mark.unit
@pytest.mark.parametrize("texte", [
    TARGET["texte"],
    "Viser une marge nette de 3 % (médiane sectorielle).",
    "Redresser la marge nette jusqu'au niveau médian.",
    "Sortir du premier quartile sur la marge nette.",
    "Ramener la marge brute au niveau du **secteur**.",
    "Atteindre la moyenne\u00a0de votre secteur sur la marge nette.",
    "Aligner la marge brute sur celle du secteur d'activité.",
    "S'aligner sur les meilleurs du secteur.",
    "Atteindre la rentabilité des entreprises du secteur.",
    "Réduire l'écart de marge nette avec le secteur.",
    "Revoir les remises. Objectif : une marge nette comparable à celle des pairs. Suivi mensuel.",
    "Écarter la référence sectorielle tant que le code NAF n'est pas vérifié.",
    "Atteindre la marge moyenne du secteur alimentaire en deux exercices.",   # the sector with its name
    "Ramener la marge nette au niveau du secteur sous deux ans.",   # whatever follows
    "Se situer au niveau de marge des entreprises du secteur alimentaire.",
    "Aligner la marge nette sur le secteur agroalimentaire.",
    "Combler l'écart de marge brute avec le secteur des grossistes.",
    "Revoir les prix d'achat pour atteindre la marge du secteur.",   # in the purpose
    "Relever la marge nette afin de rejoindre le secteur.",
    "Prendre le secteur pour référence de marge.",
    "Rattraper le retard sur le secteur pour redresser la marge nette.",   # the sector itself is aimed at
    "Rattraper le secteur pour redresser la marge nette.",
    "Se rapprocher du secteur pour améliorer la marge nette.",
    "Rejoindre le secteur pour retrouver une marge nette normale.",
    "Égaler le secteur, puis le dépasser, pour redresser la marge nette.",
    "Dépasser le secteur pour redresser la marge nette.",
    "Se caler sur le secteur pour redresser la marge nette.",
    "Combler l'écart de rentabilité avec le secteur pour améliorer le résultat.",
    "Réduire l'écart au secteur pour améliorer la rentabilité.",
    "Prendre les ratios de l'INPI comme objectif de marge.",
    "Vérifier le code NAF avant de fixer un objectif.",
    "Refaire le calcul avec une autre classe NAF.",
])
def test_an_action_that_speaks_of_the_comparison_is_seen(texte):
    assert speaks_of_the_sector(texte)


@pytest.mark.unit
@pytest.mark.parametrize("texte", [
    DELAY["texte"], OWN_TARGET["texte"], DISCOUNTS["texte"],
    "Cibler les clients du secteur de la restauration, dont la marge est plus élevée.",
    "Redresser la marge du secteur frais, la plus faible du catalogue.",
    "Négocier avec la banque un taux du secteur bancaire plus favorable.",
    "Réduire la dépendance à un seul secteur et diversifier l'exposition sectorielle.",
    "Mettre le dépôt en conformité avec les normes du secteur alimentaire (HACCP).",
    "Regrouper les achats avec un autre grossiste du secteur.",
    "Redresser la marge brute. Embaucher pour cela un acheteur issu du secteur.",
    "Suivre le délai médian de paiement et limiter l'encours au-delà de la médiane des retards.",
    "Classer les clients par quartile de chiffre d'affaires et revoir le quart le plus faible des ventes.",
    "Rejoindre une centrale d'achat du secteur pour redresser la marge brute.",
    "Demander des tarifs aux grossistes du secteur afin d'améliorer la rentabilité.",
    "Se rapprocher d'une centrale d'achat du secteur pour redresser la marge brute.",
    "Lancer un appel d'offres transport au Q1 2027 pour réduire les charges externes.",
    "Déposer les comptes de l'exercice à l'INPI avant fin juillet.",
    "Supprimer la tournée du secteur Est, dont le résultat est négatif.",
])
def test_another_action_is_not(texte):
    assert not speaks_of_the_sector(texte)


@pytest.mark.integration
def test_the_figure_of_the_median_is_seen_without_its_name():
    hidden = action("Porter la marge nette à 3,13 % en deux ans.")
    client, _view, _llm = analysed(agents=synthesis([hidden, OWN_TARGET]))
    assert actions_of(client) == [OWN_TARGET["texte"]]


@pytest.mark.unit
def test_the_figures_of_the_comparison_are_the_median_and_the_gap():
    client, _view, _llm = analysed()
    session = client.app.state.session
    outputs = session.result.state.sector_outputs
    comparison = {(PERCENT, 20.44), (PERCENT, 3.13), (POINTS, 0.44), (POINTS, 2.69)}
    figures = sector_figures(outputs, session.result.findings, session.result.balance_sheet, None)
    assert figures == comparison
    assert speaks_of_the_sector("Combler l'écart de 2,69 points de marge nette.", figures)
    assert not speaks_of_the_sector("Gagner 2,69 jours sur les créances et accorder un escompte de 0,44 %.", figures)
    # without balance sheet the gap is not known, and a figure that the company has too is its own
    own = Finding("bon", "La marge nette est de 3,13 %.", "bilan.pdf", agent="bilan")
    assert sector_figures(outputs, [own], None, None) == {(PERCENT, 20.44)}


@pytest.mark.unit
def test_what_breaks_a_rule_leaves_the_figure_of_an_action_too():
    state = RunState()
    on_360 = {**DISCOUNTS, "chiffre": "1 588 800 / 7 200 000 × 360 = 79,44 jours"}
    record_findings(state, "synthese", [{**OWN_TARGET, "chiffre": TARGET["chiffre"]}, on_360, DELAY])
    assert [f.chiffre for f in state.findings] == ["", "", DELAY["chiffre"]]


@pytest.mark.unit
def test_the_reserve_of_the_code_does_not_make_an_action_speak_of_the_sector():
    """Without the rules of the API, the Benchmark may write an action, and the code ends it with the reserve of its margin."""
    reserved = Finding("action", with_reserve(DISCOUNTS["texte"], "marge_nette_pct"), "INPI", agent="benchmark")
    assert allowed_actions([reserved], frozenset()) == ([reserved], "")


@pytest.mark.unit
def test_a_finding_that_is_not_an_action_keeps_its_comparison():
    state = RunState()
    record_findings(state, "benchmark", [{**TARGET, "type": "mauvais"}])
    assert (state.findings[0].chiffre, state.findings[0].formule) == (TARGET["chiffre"], TARGET["formule"])


# --- 3. the final answer, written by the orchestrator, has its own « Quoi faire » --------------------------------------


GOOD = "## Ce qui va bien\nLe chiffre d'affaires progresse de 20,00 % (bilan.pdf).\n"
BAD = "## Ce qui va mal\nLa marge nette, 0,44 %, est sous la médiane du secteur, 3,13 % (Ratios INPI-BCE).\n"
ACTIONS = [("Revoir les remises.", "constat du Bilan"), ("Relancer les clients\nà l'échéance.", "bilan\n(80,54 jours)")]
WRITTEN = "- Revoir les remises (constat du Bilan).\n- Relancer les clients à l'échéance (bilan (80,54 jours))."
FIGURES = frozenset({(PERCENT, 3.13), (POINTS, 2.69)})


@pytest.mark.integration
@pytest.mark.parametrize("said", [
    "Viser la médiane du secteur sur la marge nette (Benchmark).\nRevoir les remises (Bilan).",
    "- Porter la marge nette à 3,13 % (Benchmark).",
    "- Suivre les créances (créances / CA × 360).",
])
def test_the_answer_gives_the_recorded_actions_when_its_own_break_a_rule(monkeypatch, said):
    monkeypatch.setattr(end_to_end, "ANSWER", f"{GOOD}{BAD}## Quoi faire\n{said}")
    _client, view, _llm = analysed()
    assert view["result"]["answer"].startswith(f"{GOOD}{BAD}## Quoi faire\n- Revoir les remises (constat du Bilan).\n\n## Limites")
    assert view["result"]["incomplete"] is False


@pytest.mark.integration
def test_the_actions_of_the_answer_come_with_a_source_to_read_and_never_from_the_invented_data():
    invented, real = {**spec("interne"), "donnees_fictives": True}, spec("bilan")
    calls = [tool_call(f"agent_{name}", call_id=name, mission="m") for name in ("interne", "bilan", "synthese")]
    llm = RoutedFakeLLM([invented, real, synthese.SPEC], orchestrator=[*calls, text(f"{GOOD}{BAD}## Quoi faire\nViser la médiane.")],
                        interne=[record(action("Relancer Quintevel."))], bilan=[record({**OWN_TARGET, "type": "bon"})],
                        synthese=[record({**DISCOUNTS, "source": f"ventes de 7200000 EUR, INPI ; {USER_NAF_MENTION}"}),
                                  tool_call("exporter_rapport", format="markdown"), text("Fini.")])
    result = run_analysis("x", llm, specialists=[invented, real, synthese.SPEC])
    assert [f.agent for f in result.findings if f.type == "action"] == ["interne", "synthese"]
    assert result.answer.split("## Quoi faire\n")[1].split("\n\n")[0] == "- Revoir les remises (ventes de 7 200 000 €, INPI)."


@pytest.mark.unit
@pytest.mark.parametrize(("answer", "expected"), [
    (f"{GOOD}## Quoi faire\nSe rapprocher du secteur.", f"{GOOD}## Quoi faire\n{WRITTEN}"),
    (f" ## Quoi faire\n### Marges\nCombler 2,69 points.\n{BAD}", f" ## Quoi faire\n{WRITTEN}\n\n{BAD}"),
    ("## Quoi faire\n- Redresser la marge nette (objectif : rejoindre la médiane).", f"## Quoi faire\n{WRITTEN}"),   # no source says it
])
def test_the_whole_section_is_replaced_and_nothing_else(answer, expected):
    assert with_recorded_actions(answer, ACTIONS, FIGURES) == expected


@pytest.mark.unit
@pytest.mark.parametrize("answer", [
    f"{GOOD}{BAD}## Quoi faire\n- Redresser la marge brute (benchmark, Ratios INPI-BCE par secteur) en revoyant les remises.\n",
    "Viser la médiane du secteur.",   # no section: nothing is an action
])
def test_an_answer_that_breaks_no_rule_is_not_touched(answer):
    assert with_recorded_actions(answer, ACTIONS, FIGURES) == answer


@pytest.mark.unit
def test_without_a_recorded_action_the_section_says_so():
    assert with_recorded_actions("## Quoi faire\nViser la médiane.", [], FIGURES) == "## Quoi faire\nAucun constat sourcé."


# --- 4. what had led the agent to it ---------------------------------------------------------------------------------


@pytest.mark.integration
def test_the_reserves_on_the_sector_are_for_the_reader_not_for_the_agents():
    client, _view, llm = analysed()   # with a NAF code typed by the user
    sector = [f for f in client.app.state.session.result.findings if f.agent == "benchmark"]
    assert len(sector) == 2 and all(f.texte.count("Réserve : ") == 1 for f in sector)
    assert all(USER_NAF_MENTION in f.source for f in sector)
    asked = [m["content"] for agent in ("synthese", "orchestrateur") for call in llm.agents.calls_of(agent)
             for m in call["messages"] if m["role"] != "system"]
    assert any("exercice 2021" in content and "copie locale du" in content for content in asked)
    for words in ("Réserve", "non vérifié", "Sirene", "code NAF"):
        assert not any(words in content for content in asked), words


@pytest.mark.unit
@pytest.mark.parametrize("indicator", list(RESERVES))
def test_a_reserve_is_taken_off_whole_whatever_the_code_adds_to_it(indicator):
    said = "La marge est sous la médiane du secteur."
    longer = RESERVES[indicator].replace("Réserve : ", "Réserve : données de 2021, année inhabituelle (1,21 à 1,54 % avant) ; ")
    assert without_reserve(with_reserve(said, indicator)) == said
    assert without_reserve(f"{said} {longer}") == said
    assert without_reserve(f"{said} Réserve : à revoir. {longer}") == f"{said} Réserve : à revoir."   # the words of a model stay


@pytest.mark.integration
def test_the_agent_that_writes_the_actions_reads_no_figure_of_the_comparison():
    _client, _view, llm = analysed()
    [read] = {m["content"] for m in llm.agents.calls_of("synthese")[0]["messages"] if m["role"] == "user"}
    compared = [line for line in read.split("\n") if line.startswith("- [benchmark/")]
    assert compared[1].startswith("- [benchmark/mauvais] La marge nette (…) est sous la médiane du secteur (…), sous le 1er quartile. (source : ")
    assert not any("%" in line.split(" (source : ")[0] or "chiffre :" in line for line in compared) and "3,13" not in read
    assert "20,00 % cette année, contre 25,00 % l'année précédente" in read   # the figures of the company are there
    assert "classe NAF 4639, exercice 2021" in compared[1]   # its source can be cited
    assert any("3,13 %" in m["content"] for call in llm.agents.calls_of("orchestrateur") for m in call["messages"])


@pytest.mark.integration
@pytest.mark.parametrize(("reader", "figures"), [(synthese.SPEC, 0), (spec("autre"), 4)])
def test_another_agent_reads_them(reader, figures):
    """Neither in the finding, nor in the source that a model wrote, nor in the mission given by the orchestrator, which reads them."""
    compared = Finding("mauvais", "La marge nette est sous la médiane, 3,13 %.", "INPI, médiane 3,13 %", chiffre="0,44 % contre 3,13 %",
                       agent="benchmark")
    state = RunState(findings=[compared], sector_outputs={"benchmark": {"indicateurs": {}}})
    llm = RoutedFakeLLM([reader], orchestrator=[], **{reader["name"]: [record(DISCOUNTS), tool_call("exporter_rapport", format="markdown"),
                                                                       text("Fini.")]})
    AgentTool(reader, llm, state).execute({"mission": "Marge nette sous la médiane du secteur (3,13 %)."})
    assert llm.calls_of(reader["name"])[0]["messages"][1]["content"].count("3,13 %") == figures


@pytest.mark.unit
@pytest.mark.parametrize("mention", [
    NAF_MENTION, USER_NAF_MENTION, SIRENE_NAF_MENTION, USER_NAF_MENTION + CONVERTED_MENTION.format(code="46.39Y"),
    PICKED_NAF_MENTION.format(code="46.39Y"), CANDIDATE_NAF_MENTION.format(code="46.39Y"),
])
@pytest.mark.parametrize("date", ["", " — données de l'exercice 2021, lues sur data.economie.gouv.fr le 29/12/2026"])
def test_the_origin_of_the_code_is_not_for_the_agents(mention, date):
    source = "Ratios INPI-BCE par secteur, data.economie.gouv.fr, classe NAF 4639, exercice 2021"
    for link in (" ; ", ", ", " « "):
        assert without_code_mention(f"{source}{link}{mention}{date}") == source + date
    assert without_code_mention(source + date) == source + date
    [shown] = compact_result("benchmark", "terminé", "", [Finding("bon", "x", f"INPI ; {mention}{date}")])["nouveaux_constats"]
    assert shown["source"] == f"INPI{date}"


@pytest.mark.contract
def test_the_prompts():
    prompt = " ".join(synthese.SPEC["system_prompt"].split())
    assert "N'écris aucune formule" in prompt and "aucune action ne vise ni ne cite sa médiane" in prompt
