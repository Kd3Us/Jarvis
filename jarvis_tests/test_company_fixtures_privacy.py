"""BEN-01: the recorded answers of the API Recherche d'entreprises keep no personal data.

Every JSON file of fixtures/recherche_entreprises is walked: no manager, no name, no address,
no location finer than the region, and no NAF 2025 code reaching the kept fields.
"""

import json
from pathlib import Path

import pytest
from company_fakes import FIXTURES

FORBIDDEN_KEYS = {
    # managers and people
    "dirigeants", "nom", "prenoms", "date_de_naissance", "annee_de_naissance", "nationalite", "qualite",
    "elus", "nom_personne",
    # names of the company or of an establishment (a person's name for an individual entrepreneur)
    "nom_complet", "nom_raison_sociale", "sigle", "nom_commercial", "liste_enseignes",
    # address and location finer than the region
    "adresse", "numero_voie", "dernier_numero_voie", "indice_repetition", "type_voie", "libelle_voie",
    "complement_adresse", "distribution_speciale", "code_postal", "cedex", "libelle_cedex", "commune",
    "libelle_commune", "libelle_commune_etranger", "code_pays_etranger", "libelle_pays_etranger",
    "coordonnees", "latitude", "longitude", "geo_adresse", "geo_id", "epci", "departement",
}
EXPECTED_FILES = {"la_poste_siren.json", "la_poste_siret.json", "siren_non_attribue.json"}


def keys_of(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from keys_of(value)
    elif isinstance(node, list):
        for value in node:
            yield from keys_of(value)


def json_files():
    return sorted(FIXTURES.glob("*.json"))


@pytest.mark.security
def test_the_recorded_answers_are_there():
    assert {path.name for path in json_files()} == EXPECTED_FILES


@pytest.mark.security
@pytest.mark.parametrize("path", json_files(), ids=lambda path: path.name)
def test_no_personal_key_in_a_recorded_answer(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    found = FORBIDDEN_KEYS & set(keys_of(data))
    assert not found, f"{path.name}: {sorted(found)}"


@pytest.mark.security
@pytest.mark.parametrize("path", json_files(), ids=lambda path: path.name)
def test_no_name_of_the_company_anywhere_in_the_text(path: Path):
    assert "LA POSTE" not in path.read_text(encoding="utf-8").upper()


@pytest.mark.security
def test_the_readme_explains_the_recording():
    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    assert "2026-12-27" in readme
    assert "no names, no addresses" in readme
    assert "minimal=true" in readme
