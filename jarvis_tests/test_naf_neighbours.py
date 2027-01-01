"""BEN-02: the activities close to a NAF code, ranked, each one with its reason in one line.

The close codes come from the tree of the NAF rév. 2 (same class, same group, same division) and from the words of the
labels: no model, no network. Tried on several sectors: food wholesale (the demo company), electricians, restaurants,
software, and two activities that are alone in their branch. Written before the implementation (D13).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pytest
from agents.limits import AnalysisLimits, class_missing_limits
from services import naf_neighbours
from services.naf_neighbours import (
    CLASS,
    DIVISION,
    GROUP,
    MAX_CLOSE,
    UnknownNafCode,
    close_classes,
    close_codes,
    naf_label,
)
from test_api import ECHO, client_for, error_code, no_real_client  # noqa: F401 - autouse fixture

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "data" / "sector" / "naf_rev2.json"
URL = "/api/naf"
SUBCLASSES = sorted(code for code in json.loads(FILE.read_text(encoding="utf-8"))["labels"] if len(code) == 6)


def codes(code: str, limit: int | None = None) -> list[str]:
    return [close.code for close in close_codes(code, limit)]


# --- 1. the labels ------------------------------------------------------------------------------------------------


@pytest.mark.contract
def test_the_whole_nomenclature_is_there():
    data = json.loads(FILE.read_text(encoding="utf-8"))
    labels = data["labels"]
    assert Counter(len(code) for code in labels) == {2: 88, 4: 272, 5: 615, 6: 732}      # INSEE, NAF rév. 2
    assert all(re.fullmatch(r"\d\d(\.\d(\d([A-Z])?)?)?", code) for code in labels)
    assert all(code[:5] in labels and code[:4] in labels and code[:2] in labels for code in SUBCLASSES)
    assert all(label and label == " ".join(label.split()) for label in labels.values())
    assert data["source"].startswith("https://www.insee.fr/") and data["retrieved_at"] == "2026-12-28"


@pytest.mark.unit
def test_the_label_of_a_code():
    assert naf_label("46.39B") == "Commerce de gros (commerce interentreprises) alimentaire non spécialisé"
    assert naf_label("75.00Z") == "Activités vétérinaires"
    for unknown in ("46.99Z", "00.00A", "46.39b", "4639B", "", "46"):
        with pytest.raises(UnknownNafCode):
            naf_label(unknown)


# --- 2. the ranking, on several sectors ---------------------------------------------------------------------------


@pytest.mark.unit
def test_food_wholesale_the_sector_of_the_demo():
    close = close_codes("46.39B", None)
    assert [(c.code, c.level) for c in close[:3]] == [("46.39A", CLASS), ("46.38B", GROUP), ("46.31Z", GROUP)]
    # the whole group 46.3, then what sells food elsewhere in the division
    assert {c.code for c in close if c.level != DIVISION} == {c for c in SUBCLASSES if c.startswith("46.3")} - {"46.39B"}
    assert "46.17A" in [c.code for c in close if c.level == DIVISION]
    assert not any(c.code.startswith("46.5") for c in close)      # computers: nothing in common but « gros »


@pytest.mark.unit
def test_electricians():
    assert codes("43.21A")[:4] == ["43.21B", "43.22A", "43.22B", "43.29B"]
    assert "43.29A" in codes("43.21A", None)      # insulation: same group, no word in common, so after the others


@pytest.mark.unit
def test_restaurants():
    close = close_codes("56.10A", None)
    assert [c.code for c in close] == ["56.10C", "56.10B", "56.29A", "56.29B"]
    assert [c.level for c in close] == [CLASS, CLASS, DIVISION, DIVISION]


@pytest.mark.unit
def test_software():
    assert codes("62.01Z", None) == ["62.02A", "62.02B", "62.03Z", "62.09Z"]


@pytest.mark.unit
@pytest.mark.parametrize("code", ["75.00Z", "69.20Z"])
def test_an_activity_alone_in_its_branch_has_no_close_code(code):
    """Vets, accountants: an honest « none », not the least far one."""
    assert close_codes(code) == []


@pytest.mark.unit
def test_every_code_has_an_ordered_list_with_true_reasons():
    order = {CLASS: 0, GROUP: 1, DIVISION: 2}
    digits = {CLASS: 5, GROUP: 4, DIVISION: 2}
    for code in SUBCLASSES:
        close = close_codes(code, None)
        assert code not in [c.code for c in close] and len({c.code for c in close}) == len(close)
        assert [order[c.level] for c in close] == sorted(order[c.level] for c in close)
        for c in close:
            shared = digits[c.level]
            assert c.code[:shared] == code[:shared] and c.label == naf_label(c.code)
            assert code[:shared] in c.reason and "\n" not in c.reason and c.reason.endswith(".") and ".." not in c.reason
            assert all(word in c.label.lower() for word in c.shared_words)
            assert c.level != DIVISION or c.shared_words      # a whole division is too wide without a word in common
        assert close_codes(code) == close[:MAX_CLOSE]


@pytest.mark.unit
def test_the_reason_in_one_line():
    [same_class, same_group] = close_codes("46.39B", 2)
    assert same_class.reason == "Même classe 46.39 : Commerce de gros non spécialisé de denrées, boissons et tabac."
    assert same_group.reason == ("Même groupe 46.3 : Commerce de gros de produits alimentaires, de boissons et de tabac. "
                                 "Mot commun : alimentaire.")
    words = next(c for c in close_codes("43.21A", None) if c.code == "43.21B").reason
    assert words.endswith("Mots communs : installation, électrique.")


@pytest.mark.unit
def test_common_words_say_nothing():
    """« commerce », « fabrication », « spécialisé » are in dozens of labels: they bring no activity closer."""
    seen = {word for code in SUBCLASSES for c in close_codes(code, None) for word in c.shared_words}
    assert seen and not seen & {"commerce", "gros", "interentreprises", "fabrication", "spécialisé", "détail", "produits", "services",
                                "autres", "activités", "tous", "sans"}


@pytest.mark.unit
def test_rare_words_that_name_no_activity_bring_nothing_closer():
    assert codes("47.22Z", 3) == ["47.21Z", "47.23Z", "47.24Z"]      # butcher: not the tobacconist first (« à base de »)
    assert codes("71.12B") == ["71.12A", "71.11Z"]                   # engineers: not the car inspection (« technique »)
    assert codes("74.10Z") == []                                     # « spécialisées », as « spécialisé »
    assert codes("30.92Z") == ["30.91Z", "30.99Z"]                   # bicycles: not the military vehicles
    assert close_classes("1071") == ["10.72Z", "10.73Z"]             # bakery: not the industrial meat (« industrielle »)
    assert close_classes("1072") == ["10.71A", "10.73Z"]             # biscuits « de conservation »: not the slaughterhouse


@pytest.mark.unit
def test_the_one_word_of_the_division_when_nothing_else_is_close():
    assert codes("56.30Z") == ["56.10A", "56.10C", "56.29A", "56.29B"]      # bar: « Restauration »
    assert codes("55.30Z") == ["55.10Z", "55.20Z", "55.90Z"]                # campsite: « Hébergement »
    assert codes("68.31Z") == ["68.32A", "68.32B", "68.10Z", "68.20B"]      # « immobilières » and « immobiliers »
    assert codes("74.20Z") == []                                            # photographers: « Autres activités… » names no trade


# --- 3. the sector data has no row for the activity ---------------------------------------------------------------


@pytest.mark.unit
def test_when_the_class_is_absent_from_the_ratios_other_classes_are_proposed():
    [limit] = class_missing_limits(AnalysisLimits(sector_class_missing="4639"))
    assert limit["text"] == ("Comparaison sectorielle non réalisée : classe NAF 4639 absente des ratios INPI. "
                             "Activités proches à essayer dans « Code NAF », avant une nouvelle analyse : "
                             "46.38B (Commerce de gros alimentaire spécialisé divers) ; "
                             "46.31Z (Commerce de gros de fruits et légumes) ; "
                             "46.32A (Commerce de gros de viandes de boucherie).")
    assert "46.39" not in limit["text"].split("INPI.")[1]      # the same class would give the same answer
    [limit] = class_missing_limits(AnalysisLimits(sector_class_missing="5610"))
    # 56.29B is in the same class: it would teach nothing more
    assert limit["text"].endswith("avant une nouvelle analyse : 56.29A (Restauration collective sous contrat).")


@pytest.mark.unit
@pytest.mark.parametrize("absent", ["7500", "0000", "46"])
def test_nothing_is_proposed_when_nothing_is_close(absent):
    [limit] = class_missing_limits(AnalysisLimits(sector_class_missing=absent))
    assert limit["text"] == f"Comparaison sectorielle non réalisée : classe NAF {absent} absente des ratios INPI."


@pytest.mark.unit
def test_a_missing_file_does_not_stop_an_analysis(monkeypatch, tmp_path):
    monkeypatch.setattr(naf_neighbours, "FILE", tmp_path / "absent.json")
    naf_neighbours.labels.cache_clear()
    try:
        [limit] = class_missing_limits(AnalysisLimits(sector_class_missing="4639"))
        assert limit["text"].endswith("absente des ratios INPI.")
    finally:
        monkeypatch.undo()
        naf_neighbours.labels.cache_clear()


# --- 4. the route ---------------------------------------------------------------------------------------------------


@pytest.mark.contract
def test_the_route_gives_the_label_and_the_close_codes():
    answer = client_for().get(URL, params={"code": " 46.39b "})
    assert answer.status_code == 200
    body = answer.json()
    assert set(body) == {"code", "label", "compared_class", "close"}
    assert (body["code"], body["label"], body["compared_class"]) == ("46.39B", naf_label("46.39B"), "46.39")
    assert len(body["close"]) == MAX_CLOSE
    assert body["close"][0] == {"code": "46.39A", "label": naf_label("46.39A"), "level": CLASS,
                                "reason": close_codes("46.39B")[0].reason}


@pytest.mark.contract
@pytest.mark.parametrize("code, status, error", [("46.99Z", 404, "naf_not_found"), ("4639B", 400, "invalid_naf"),
                                                 ("", 400, "invalid_naf"), (None, 400, "invalid_request")])
def test_a_wrong_code_is_refused_with_a_sentence(code, status, error):
    answer = client_for().get(URL, params={} if code is None else {"code": code})
    assert (answer.status_code, error_code(answer)) == (status, error)
    assert answer.json()["error"]["message"].endswith(".")


@pytest.mark.security
def test_the_route_is_local_only_and_works_during_an_analysis(monkeypatch):
    client = client_for()
    assert client.get(URL, params={"code": "46.39B"}, headers={"Origin": "https://exemple.invalid"}).status_code == 403
    monkeypatch.setattr(client.app.state.session, "status", "en_cours")
    assert client.get(URL, params={"code": "46.39B"}, headers=ECHO).status_code == 200
