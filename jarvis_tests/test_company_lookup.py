"""BEN-01: company lookup by SIREN / SIRET (services/company_lookup.py). No network: fake fetch.

1. Identifier: spaces removed, 9 or 14 digits, Luhn key; refused before any call.
2. Profile: NAF code, legal form (INSEE level II), headcount band, region, labels from the
   INSEE tables (sources below). The code itself says its version of the NAF (BEN-06).
3. Cache: 24 h, bounded, « not found » cached, failures never.
4. Errors: one clear message per cause, always ending with the manual path; logs without SIREN.

INSEE sources read on 2026-12-27:
- legal categories, level II: https://www.insee.fr/fr/statistiques/fichier/2028129/cj_septembre_2022.xls
  (« Catégories juridiques, Dernière mise à jour le 1er septembre 2022 »); 00 and 10 carry the
  label of their level I row in the file.
- regions: https://www.insee.fr/fr/statistiques/fichier/8740222/v_region_2026.csv (COG au 1er janvier 2026)
- headcount bands: https://www.insee.fr/fr/information/1896441, modalities of EFF_TR
  (« Tranche des effectifs salariés de l'entreprise »), copied as written.
NAF 2025: https://www.insee.fr/fr/information/9053325 (the Sirene API gives the activity of active
units in NAF 2025 from 5-6 January 2027, same format).
"""

import logging
from datetime import date

import pytest
from company_fakes import (
    AFTER_NAF_2025,
    BAD_KEY_SIREN,
    BEFORE_NAF_2025,
    LA_POSTE_SIREN,
    LA_POSTE_SIRET,
    UNASSIGNED_SIREN,
    Clock,
    FakeFetch,
    Today,
    la_poste_fields,
)
from externals_api.base_api import ExternalApiError
from services.company_lookup import (
    CACHE_SECONDS,
    HEADCOUNT_BANDS,
    LEGAL_FORMS,
    MANUAL_PATH,
    MAX_CACHE_ENTRIES,
    NOMENCLATURE_2025,
    NOMENCLATURE_REV2,
    REGIONS,
    CompanyLookup,
    CompanyLookupError,
    InvalidIdentifier,
    luhn_valid,
    normalize_identifier,
    siren_of,
)

EXPECTED_LEGAL_FORMS = {
    "00": "Organisme de placement collectif en valeurs mobilières sans personnalité morale",
    "10": "Entrepreneur individuel",
    "21": "Indivision",
    "22": "Société créée de fait",
    "23": "Société en participation",
    "24": "Fiducie",
    "27": "Paroisse hors zone concordataire",
    "28": "Assujetti unique à la TVA",
    "29": "Autre groupement de droit privé non doté de la personnalité morale",
    "31": "Personne morale de droit étranger, immatriculée au RCS (registre du commerce et des sociétés)",
    "32": "Personne morale de droit étranger, non immatriculée au RCS",
    "41": "Etablissement public ou régie à caractère industriel ou commercial",
    "51": "Société coopérative commerciale particulière",
    "52": "Société en nom collectif",
    "53": "Société en commandite",
    "54": "Société à responsabilité limitée (SARL)",
    "55": "Société anonyme à conseil d'administration",
    "56": "Société anonyme à directoire",
    "57": "Société par actions simplifiée",
    "58": "Société européenne",
    "61": "Caisse d'épargne et de prévoyance",
    "62": "Groupement d'intérêt économique",
    "63": "Société coopérative agricole",
    "64": "Société d'assurance mutuelle",
    "65": "Société civile",
    "69": "Autre personne morale de droit privé inscrite au registre du commerce et des sociétés",
    "71": "Administration de l'état",
    "72": "Collectivité territoriale",
    "73": "Etablissement public administratif",
    "74": "Autre personne morale de droit public administratif",
    "81": "Organisme gérant un régime de protection sociale à adhésion obligatoire",
    "82": "Organisme mutualiste",
    "83": "Comité d'entreprise",
    "84": "Organisme professionnel",
    "85": "Organisme de retraite à adhésion non obligatoire",
    "91": "Syndicat de propriétaires",
    "92": "Association loi 1901 ou assimilé",
    "93": "Fondation",
    "99": "Autre personne morale de droit privé",
}
EXPECTED_REGIONS = {
    "01": "Guadeloupe", "02": "Martinique", "03": "Guyane", "04": "La Réunion", "06": "Mayotte",
    "11": "Île-de-France", "24": "Centre-Val de Loire", "27": "Bourgogne-Franche-Comté", "28": "Normandie",
    "32": "Hauts-de-France", "44": "Grand Est", "52": "Pays de la Loire", "53": "Bretagne",
    "75": "Nouvelle-Aquitaine", "76": "Occitanie", "84": "Auvergne-Rhône-Alpes",
    "93": "Provence-Alpes-Côte d'Azur", "94": "Corse",
}
EXPECTED_HEADCOUNT_BANDS = {
    "NN": "Effectif inconnu", "00": "Effectif nul", "01": "1 à 2", "02": "3 à 5", "03": "6 à 9",
    "11": "10 à 19", "12": "20 à 49", "21": "50 à 99", "22": "100 à 199 salariés",
    "31": "200 à 249 salariés", "32": "250 à 499 salariés", "41": "500 à 999 salariés",
    "42": "1000 à 1999 salariés", "51": "2000 à 4999 salariés", "52": "5000 à 9999 salariés",
    "53": "10 000 salariés et plus",
}


def lookup_with(answers=None, error=None, today=None, clock=None):
    fetch = FakeFetch(answers if answers is not None else {LA_POSTE_SIREN: la_poste_fields()}, error=error)
    lookup = CompanyLookup(fetch=fetch, clock=clock or Clock(), today=today or Today())
    return lookup, fetch


# --- 1. identifier -----------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("raw", "expected"), [
    ("356000000", "356000000"),
    ("356 000 000", "356000000"),
    (" 356 000 000 ", "356000000"),
    ("356\u00a0000\u00a0000", "356000000"),            # non-breaking spaces of a copy-paste
    ("356 000 000 00048", "35600000000048"),
    ("35600000000048", "35600000000048"),
])
def test_spaces_are_removed_and_9_or_14_digits_are_kept(raw, expected):
    assert normalize_identifier(raw) == expected


@pytest.mark.security
@pytest.mark.parametrize("raw", ["", "   ", "35600000", "3560000000", "356000000000", "35600000A",
                                 "356-000-000", "356.000.000", "３５６０００００００", BAD_KEY_SIREN, "35600000000049",
                                 "356000000;DROP", None, 356000000])
def test_a_wrong_format_or_key_is_refused_with_a_clear_message(raw):
    with pytest.raises(InvalidIdentifier) as error:
        normalize_identifier(raw)
    assert "SIREN" in str(error.value) and "SIRET" in str(error.value)


@pytest.mark.unit
@pytest.mark.parametrize(("digits", "valid"), [
    (LA_POSTE_SIREN, True), (LA_POSTE_SIRET, True), (UNASSIGNED_SIREN, True), (BAD_KEY_SIREN, False),
])
def test_the_luhn_key(digits, valid):
    assert luhn_valid(digits) is valid


@pytest.mark.unit
def test_the_siren_of_a_siret_is_its_first_9_digits():
    assert siren_of(LA_POSTE_SIRET) == LA_POSTE_SIREN
    assert siren_of(LA_POSTE_SIREN) == LA_POSTE_SIREN


@pytest.mark.security
def test_an_invalid_identifier_never_reaches_the_api():
    lookup, fetch = lookup_with()
    with pytest.raises(InvalidIdentifier):
        lookup.lookup(BAD_KEY_SIREN)
    assert fetch.calls == []


# --- 2. profile and labels ---------------------------------------------------------------------------


@pytest.mark.unit
def test_the_insee_tables_are_the_verified_ones():
    assert LEGAL_FORMS == EXPECTED_LEGAL_FORMS
    assert REGIONS == EXPECTED_REGIONS
    assert HEADCOUNT_BANDS == EXPECTED_HEADCOUNT_BANDS


@pytest.mark.unit
def test_the_profile_of_the_recorded_company():
    lookup, fetch = lookup_with()
    profile = lookup.lookup("356 000 000")
    assert fetch.calls == [LA_POSTE_SIREN]
    assert profile.siren == LA_POSTE_SIREN
    assert profile.code_naf == "53.10Z"
    assert profile.nomenclature == NOMENCLATURE_REV2 == "rév. 2"
    assert profile.naf_for_benchmark == "53.10Z"
    assert (profile.forme_juridique_code, profile.forme_juridique) == ("5510", "Société anonyme à conseil d'administration")
    assert (profile.effectif_code, profile.effectif, profile.effectif_annee) == ("53", "10 000 salariés et plus", "2024")
    assert (profile.region_code, profile.region) == ("11", "Île-de-France")
    assert profile.active is True
    assert profile.consulted_on == BEFORE_NAF_2025


@pytest.mark.unit
def test_a_siret_is_looked_up_as_is():
    lookup, fetch = lookup_with({LA_POSTE_SIRET: la_poste_fields(region="53")})
    assert lookup.lookup(LA_POSTE_SIRET).region == "Bretagne"
    assert fetch.calls == [LA_POSTE_SIRET]


@pytest.mark.unit
def test_unknown_codes_keep_their_code_without_a_label():
    lookup, _ = lookup_with({LA_POSTE_SIREN: la_poste_fields(nature_juridique="4999", region="975",
                                                            tranche_effectif_salarie="99")})
    profile = lookup.lookup(LA_POSTE_SIREN)
    assert (profile.forme_juridique_code, profile.forme_juridique) == ("4999", None)
    assert (profile.region_code, profile.region) == ("975", None)
    assert (profile.effectif_code, profile.effectif) == ("99", None)


@pytest.mark.unit
def test_missing_fields_stay_empty():
    lookup, _ = lookup_with({LA_POSTE_SIREN: la_poste_fields(nature_juridique=None, region=None,
                                                            tranche_effectif_salarie=None,
                                                            annee_tranche_effectif_salarie=None)})
    profile = lookup.lookup(LA_POSTE_SIREN)
    assert profile.forme_juridique is None and profile.forme_juridique_code is None
    assert profile.region is None and profile.effectif is None and profile.effectif_annee is None


@pytest.mark.unit
def test_a_ceased_company_is_flagged():
    lookup, _ = lookup_with({LA_POSTE_SIREN: la_poste_fields(etat_administratif="C")})
    assert lookup.lookup(LA_POSTE_SIREN).active is False


@pytest.mark.security
@pytest.mark.parametrize("code", ["53.10", "5310Z", "53.10z", "51.4S", "53.10Z<script>", " 53.10Z"])
def test_a_naf_code_of_another_format_is_never_usable(code):
    lookup, _ = lookup_with({LA_POSTE_SIREN: la_poste_fields(activite_principale=code)})
    profile = lookup.lookup(LA_POSTE_SIREN)
    assert profile.code_naf is None
    assert profile.naf_for_benchmark is None


@pytest.mark.unit
def test_the_json_of_the_profile_has_no_name_and_says_if_the_code_goes_to_the_benchmark():
    lookup, _ = lookup_with()
    assert lookup.lookup(LA_POSTE_SIREN).to_json() == {
        "siren": LA_POSTE_SIREN,
        "code_naf": "53.10Z",
        "nomenclature": "rév. 2",
        "naf_transmis": True,
        "conversion": None,
        "forme_juridique": {"code": "5510", "libelle": "Société anonyme à conseil d'administration"},
        "effectif": {"code": "53", "libelle": "10 000 salariés et plus", "annee": "2024"},
        "region": {"code": "11", "libelle": "Île-de-France"},
        "active": True,
        "consulte_le": "2026-12-27",
    }


# --- version of the NAF code (BEN-06: NAF 2025 in Sirene from 5-6 January 2027) ------------------------


@pytest.mark.unit
@pytest.mark.parametrize("day", [BEFORE_NAF_2025, date(2027, 1, 2), AFTER_NAF_2025])
def test_a_rev2_code_is_used_whatever_the_day(day):
    """The directory still gives them until 5 January, and later for a company that ceased."""
    lookup, _ = lookup_with(today=Today(day))
    profile = lookup.lookup(LA_POSTE_SIREN)
    assert (profile.code_naf, profile.nomenclature) == ("53.10Z", NOMENCLATURE_REV2)
    assert (profile.naf_for_benchmark, profile.conversion) == ("53.10Z", None)


@pytest.mark.unit
def test_a_naf_2025_code_is_converted_with_the_table_of_the_insee():
    lookup, _ = lookup_with({LA_POSTE_SIREN: la_poste_fields(activite_principale="53.10Y")}, today=Today(AFTER_NAF_2025))
    profile = lookup.lookup(LA_POSTE_SIREN)
    assert (profile.code_naf, profile.nomenclature) == ("53.10Y", NOMENCLATURE_2025) == ("53.10Y", "2025")
    assert profile.naf_for_benchmark == "53.10Z"
    shown = profile.to_json()
    assert (shown["code_naf"], shown["naf_transmis"]) == ("53.10Y", True)
    assert shown["conversion"] == {
        "code": "53.10Y", "label": "Activités de poste dans le cadre d’une obligation de service universel",
        "equivalents": [{"code": "53.10Z", "label": "Activités de poste dans le cadre d'une obligation de service universel"}],
        "compared_class": "53.10",
    }


@pytest.mark.unit
@pytest.mark.parametrize(("code", "nomenclature", "equivalents"), [
    ("47.24Y", "2025", 6),        # several classes: someone has to choose
    ("46.89Y", "2025", 0),        # no equivalent known by the Insee
    ("00.00Z", "inconnue", None),
])
def test_without_a_single_class_the_code_is_shown_but_not_given_to_the_benchmark(code, nomenclature, equivalents):
    lookup, _ = lookup_with({LA_POSTE_SIREN: la_poste_fields(activite_principale=code)}, today=Today(AFTER_NAF_2025))
    profile = lookup.lookup(LA_POSTE_SIREN)
    assert (profile.code_naf, profile.nomenclature, profile.naf_for_benchmark) == (code, nomenclature, None)
    shown = profile.to_json()
    assert shown["naf_transmis"] is False
    assert (len(shown["conversion"]["equivalents"]) if shown["conversion"] else None) == equivalents


@pytest.mark.unit
def test_a_code_read_before_the_switch_is_still_right_after_it():
    """The version is in the code: the cache does not have to forget it at midnight."""
    today, clock = Today(date(2026, 12, 31)), Clock()
    lookup, fetch = lookup_with(today=today, clock=clock)
    before = lookup.lookup(LA_POSTE_SIREN)
    today.day, clock.now = date(2027, 1, 1), clock.now + 60          # well within the 24 h of the cache
    assert lookup.lookup(LA_POSTE_SIREN) == before
    assert len(fetch.calls) == 1 and before.naf_for_benchmark == "53.10Z"


# --- 3. cache ----------------------------------------------------------------------------------------


@pytest.mark.unit
def test_a_second_lookup_within_24_hours_uses_the_cache():
    clock = Clock()
    lookup, fetch = lookup_with(clock=clock)
    first = lookup.lookup(LA_POSTE_SIREN)
    clock.now += CACHE_SECONDS - 1
    assert lookup.lookup("356 000 000") == first
    assert fetch.calls == [LA_POSTE_SIREN]
    assert CACHE_SECONDS == 24 * 3600


@pytest.mark.unit
def test_after_24_hours_the_api_is_asked_again():
    clock = Clock()
    lookup, fetch = lookup_with(clock=clock)
    lookup.lookup(LA_POSTE_SIREN)
    clock.now += CACHE_SECONDS
    lookup.lookup(LA_POSTE_SIREN)
    assert len(fetch.calls) == 2


@pytest.mark.unit
def test_not_found_is_cached_too():
    lookup, fetch = lookup_with({})
    for _ in range(2):
        with pytest.raises(CompanyLookupError) as error:
            lookup.lookup(UNASSIGNED_SIREN)
        assert error.value.code == "not_found"
    assert fetch.calls == [UNASSIGNED_SIREN]


@pytest.mark.unit
def test_a_failure_is_never_cached():
    lookup, fetch = lookup_with(error=ExternalApiError("timeout", "délai dépassé"))
    for _ in range(2):
        with pytest.raises(CompanyLookupError):
            lookup.lookup(LA_POSTE_SIREN)
    assert len(fetch.calls) == 2
    fetch.error = None
    fetch.answers = {LA_POSTE_SIREN: la_poste_fields()}
    assert lookup.lookup(LA_POSTE_SIREN).code_naf == "53.10Z"


@pytest.mark.unit
def test_the_cache_is_bounded():
    answers = {}
    sirens = []
    for number in range(100000000, 100000000 + 3000):
        digits = str(number)
        if luhn_valid(digits):
            sirens.append(digits)
            answers[digits] = la_poste_fields(siren=digits)
        if len(sirens) > MAX_CACHE_ENTRIES:
            break
    lookup, fetch = lookup_with(answers)
    for siren in sirens:
        lookup.lookup(siren)
    assert MAX_CACHE_ENTRIES == 256
    assert lookup.cache_size <= MAX_CACHE_ENTRIES
    lookup.lookup(sirens[-1])                           # the latest one is still cached
    assert len(fetch.calls) == len(sirens)


@pytest.mark.security
def test_the_cache_holds_profiles_only():
    lookup, _ = lookup_with({LA_POSTE_SIREN: {**la_poste_fields(), "nom_complet": "NOM FICTIF"}})
    profile = lookup.lookup(LA_POSTE_SIREN)
    assert "NOM FICTIF" not in repr(profile)
    assert "NOM FICTIF" not in repr(profile.to_json())


# --- 4. errors and logs ------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("failure", "code", "start"), [
    (ExternalApiError("timeout", "délai dépassé"), "unavailable", "Le service Recherche d'entreprises ne répond pas."),
    (ExternalApiError("network", "réseau indisponible"), "unavailable", "Le service Recherche d'entreprises ne répond pas."),
    (ExternalApiError("http_503", "erreur HTTP 503"), "unavailable", "Le service Recherche d'entreprises ne répond pas."),
    (ExternalApiError("rate_limit", "trop de requêtes (HTTP 429)"), "rate_limit",
     "Trop de recherches en peu de temps : réessayez dans un moment."),
    (ExternalApiError("invalid", "réponse illisible"), "invalid", "Réponse illisible du service Recherche d'entreprises."),
    (ExternalApiError("empty", "réponse vide"), "invalid", "Réponse illisible du service Recherche d'entreprises."),
])
def test_each_failure_gives_a_clear_message_and_the_manual_path(failure, code, start):
    lookup, _ = lookup_with(error=failure)
    with pytest.raises(CompanyLookupError) as error:
        lookup.lookup(LA_POSTE_SIREN)
    assert error.value.code == code
    assert error.value.message == f"{start} {MANUAL_PATH}"
    assert MANUAL_PATH == "Saisissez le code NAF à la main (format 00.00A)."
    assert LA_POSTE_SIREN not in error.value.message


@pytest.mark.unit
def test_not_found_says_so_with_the_manual_path():
    lookup, _ = lookup_with({})
    with pytest.raises(CompanyLookupError) as error:
        lookup.lookup(UNASSIGNED_SIREN)
    assert error.value.message == (
        f"Entreprise introuvable ou non diffusible dans le répertoire Sirene. {MANUAL_PATH}")


@pytest.mark.security
def test_logs_say_what_happened_without_the_identifier(caplog):
    caplog.set_level(logging.INFO)
    lookup, _ = lookup_with()
    lookup.lookup(LA_POSTE_SIREN)
    lookup.lookup(LA_POSTE_SIREN)
    failing, _ = lookup_with(error=ExternalApiError("timeout", "délai dépassé"))
    with pytest.raises(CompanyLookupError):
        failing.lookup(LA_POSTE_SIRET)
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("company_lookup")]
    assert len(lines) == 3
    assert "ok=True" in lines[0] and "cached=False" in lines[0]
    assert "cached=True" in lines[1]
    assert "ok=False" in lines[2] and "reason=timeout" in lines[2]
    assert all("duration_ms=" in line for line in lines)
    assert not any(LA_POSTE_SIREN in r.getMessage() for r in caplog.records)
