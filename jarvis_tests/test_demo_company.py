"""DAT-11: the demo company matches the persona (B2B food wholesale in Lyon, NAF 46.39B).

Sorvenac Distribution SAS (fictitious) replaces Mirabel Équipements SAS in ``data/bilan.pdf`` and
``data/internal``. The figures themselves are checked by test_bilan_pdf.py and
test_internal_data.py; these tests check what DAT-11 adds:
- no trace of the former company in the demo data and in the demo guide;
- the client names are the ones checked against the API recherche-entreprises (27/12/2026:
  no company of that name), so that a new name cannot slip in unchecked;
- the real sector reference of class 4639 exists for the revenue band of both years, and the
  story crosses it (gross margin above the median in N-1, under it in N);
- the internal margin objective is the same in the two documents that quote it, and sits
  between the two years.
"""

import csv
import json
import re
from pathlib import Path

import pytest
from agents.specialists.benchmark import SPEC
from jsonschema import Draft202012Validator
from test_bilan_pdf import RESULTAT, table
from tools.documents import PdfTextExtractor
from tools.sector_benchmark import ORIGIN_LOCAL_COPY

ROOT = Path(__file__).resolve().parents[1]
BILAN_PDF = ROOT / "data" / "bilan.pdf"
INTERNAL_DIR = ROOT / "data" / "internal"
DEMO_GUIDE = ROOT / "docs" / "DEMO.md"
SCHEMA_FILE = ROOT / "docs" / "schemas" / "balance_sheet.schema.json"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

COMPANY = "Sorvenac Distribution SAS"
NAF_CODE = "46.39B"
FORMER_NAMES = (
    "Mirabel", "Restauval", "Ormeaux", "Cantine Verte", "Bistrot du Quai", "Belvue", "Saveurs d'Ouest",
    "Campus Hôtelier Arvel", "Nonna Lisa", "Les Tilleuls", "Food Court Atlas",
)
FORMER_NAF = ("46.69C", "4669")
FORMER = re.compile(r"\b(?:" + "|".join(map(re.escape, FORMER_NAMES + FORMER_NAF)) + r")\b", re.IGNORECASE)
# Checked on 27/12/2026 with the API recherche-entreprises: no company answers to these names.
CHECKED_CLIENTS = {
    "CL-001": "Quintevel Restauration (fictif)",
    "CL-002": "Bouchon Corvaline (fictif)",
    "CL-003": "Hôtel Ormelac (fictif)",
    "CL-004": "Épicerie Tessaroux (fictif)",
    "CL-005": "Traiteur Oudrevel (fictif)",
    "CL-006": "Résidence Malvreuse (fictif)",
    "CL-007": "Snack Tarvelli (fictif)",
    "CL-008": "Cantines Solvières (fictif)",
    "CL-009": "Boulangerie Pernavet (fictif)",
    "CL-010": "Auberge Clavendrin (fictif)",
}
SECTOR_SOURCE_4639 = ("Ratios INPI-BCE par secteur, data.economie.gouv.fr, classe NAF 4639, exercice 2021, "
                      "CA 2M-10M, 162 entreprises")
GROSS_MARGIN_4639 = {"q25": 15.83, "q50": 20.44, "q75": 27.53}
NET_MARGIN_4639 = {"q25": 1.3, "q50": 3.13, "q75": 5.64}
OBJECTIVE = re.compile(r"marge brute[^\n]*?au moins (\d+) %", re.IGNORECASE)


def former_names_in(text: str) -> list[str]:
    return FORMER.findall(text)


def internal_files() -> list[Path]:
    return sorted(path for path in INTERNAL_DIR.rglob("*") if path.suffix in {".md", ".csv"})


def read_crm() -> list[dict]:
    with (INTERNAL_DIR / "crm_clients.csv").open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


def pdf_text() -> str:
    return PdfTextExtractor().extract_text(BILAN_PDF.read_bytes())


def gross_margin(year: int) -> float:
    r = {label: values[year] for label, values in table(RESULTAT).items()}
    return (r["Chiffre d'affaires net"] - r["Achats consommés de marchandises"]) / r["Chiffre d'affaires net"] * 100


def net_margin(year: int) -> float:
    r = {label: values[year] for label, values in table(RESULTAT).items()}
    return r["RÉSULTAT NET"] / r["Chiffre d'affaires net"] * 100


def sector_reference(revenue: float) -> dict:
    """The real tool of the Benchmark; conftest blocks the network, so the committed copy answers."""
    tool = next(t for t in SPEC["tools"] if t.name == "lire_reference_secteur")
    return tool.execute({"code_naf": NAF_CODE, "chiffre_affaires_euros": revenue})


# --- no trace of the former company ----------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("path", internal_files(), ids=lambda path: path.name)
def test_no_former_name_in_the_internal_data(path):
    assert former_names_in(path.read_text(encoding="utf-8")) == []


@pytest.mark.unit
def test_no_former_name_in_the_demo_pdf():
    assert former_names_in(pdf_text()) == []
    assert " ".join(pdf_text().split()).startswith(COMPANY)


@pytest.mark.unit
def test_the_demo_guide_names_the_new_company_and_types_its_naf_code():
    guide = DEMO_GUIDE.read_text(encoding="utf-8")
    assert former_names_in(guide) == []
    assert "Sorvenac Distribution" in guide
    assert NAF_CODE in guide
    assert "classe NAF 4639" in guide and "CA 2M-10M" in guide


@pytest.mark.unit
def test_the_internal_readme_describes_the_new_company():
    readme = (INTERNAL_DIR / "README.md").read_text(encoding="utf-8")
    assert f"{COMPANY} (fictitious)" in readme
    assert NAF_CODE in readme


# --- CTR-01 fixtures: the demo one is data/bilan.pdf, the complete one stays the former example ------


@pytest.mark.unit
def test_the_demo_fixture_follows_the_schema_and_names_the_company():
    schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    demo = json.loads((FIXTURES / "balance_sheet_demo.json").read_text(encoding="utf-8"))
    assert [error.message for error in Draft202012Validator(schema).iter_errors(demo)] == []
    assert demo["document"]["company_name"]["value"] == COMPANY
    assert demo["income_statement"]["revenue"]["n"]["value"] == table(RESULTAT)["Chiffre d'affaires net"][0]


@pytest.mark.unit
def test_the_complete_fixture_stays_the_former_fictitious_example():
    complete = json.loads((FIXTURES / "balance_sheet_complete.json").read_text(encoding="utf-8"))
    assert complete["document"]["company_name"]["value"] == "Mirabel Équipements SAS"


# --- names checked against the company register ------------------------------------------------------


@pytest.mark.unit
def test_crm_clients_are_exactly_the_names_checked_against_the_company_register():
    assert {row["client_id"]: row["nom"] for row in read_crm()} == CHECKED_CLIENTS


@pytest.mark.unit
def test_every_client_of_the_emails_and_notes_is_a_crm_client():
    known = set(CHECKED_CLIENTS) | {"interne"}
    headers = {path.name: re.search(r"^client: (.+)$", path.read_text(encoding="utf-8"), re.MULTILINE)
               for path in sorted(INTERNAL_DIR.glob("emails/*.md")) + sorted(INTERNAL_DIR.glob("notes/*.md"))}
    assert {name: match.group(1).strip() for name, match in headers.items() if match is None
            or match.group(1).strip() not in known} == {}


# --- real sector reference of class 4639 ---------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize("year", [0, 1], ids=["N", "N-1"])
def test_the_sector_reference_of_class_4639_exists_for_the_band_of_both_years(year):
    result = sector_reference(table(RESULTAT)["Chiffre d'affaires net"][year])
    assert result["disponible"] is True
    assert result["origine"] == ORIGIN_LOCAL_COPY
    assert result["source"] == SECTOR_SOURCE_4639
    assert result["data_year"] == "2021"
    assert result["indicateurs"]["marge_brute_pct"] == GROSS_MARGIN_4639
    assert result["indicateurs"]["marge_nette_pct"] == NET_MARGIN_4639


@pytest.mark.unit
def test_the_story_crosses_the_sector_reference():
    # what the Benchmark should find: gross margin from above the median to under it,
    # net margin from about the median to under the first quartile
    assert round(gross_margin(1), 1) == 25.0 and round(gross_margin(0), 1) == 20.0
    assert gross_margin(1) > GROSS_MARGIN_4639["q50"] > gross_margin(0) > GROSS_MARGIN_4639["q25"]
    assert round(net_margin(1), 2) == 3.15 and round(net_margin(0), 2) == 0.44
    assert net_margin(1) > NET_MARGIN_4639["q50"] and net_margin(0) < NET_MARGIN_4639["q25"]


# --- internal margin objective ---------------------------------------------------------------------------


@pytest.mark.unit
def test_the_internal_margin_objective_is_the_same_in_both_documents_and_between_the_two_years():
    documents = (INTERNAL_DIR / "notes" / "politique_remises.md", INTERNAL_DIR / "interpretation_ratios.md")
    objectives = {path.name: OBJECTIVE.findall(path.read_text(encoding="utf-8")) for path in documents}
    assert objectives == {"politique_remises.md": ["23"], "interpretation_ratios.md": ["23"]}
    assert gross_margin(1) > 23 > gross_margin(0)
