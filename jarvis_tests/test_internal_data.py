"""Checks on the fictitious internal data (MVP-06).

The data must stay fictitious, consistent with its story and usable by the RAG.
"""

import csv
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "internal"
RAG_FILES = sorted(DATA_DIR.glob("emails/*.md")) + sorted(DATA_DIR.glob("notes/*.md")) + [
    DATA_DIR / "interpretation_ratios.md"
]
INJECTION_EMAIL = DATA_DIR / "emails" / "2025-12-11_auberge_clavendrin_commande_fetes.md"


def read_csv(name: str) -> list[dict]:
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_header(path: Path) -> dict:
    """Return the metadata between the two '---' lines at the top of a document.

    Every failure names the file and, when it applies, the bad line.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines and lines[0] == "---", f"{path.name}: missing metadata header"
    assert "---" in lines[1:], f"{path.name}: metadata header is not closed by '---'"
    end = lines.index("---", 1)
    header = {}
    for number, line in enumerate(lines[1:end], start=2):
        key, separator, value = line.partition(": ")
        assert separator and key, f"{path.name}, line {number}: expected 'key: value', got {line!r}"
        header[key] = value
    return header


def test_about_twenty_emails():
    assert 18 <= len(list(DATA_DIR.glob("emails/*.md"))) <= 25


@pytest.mark.parametrize("path", RAG_FILES, ids=lambda p: p.name)
def test_rag_documents_have_metadata_and_are_fictitious(path):
    header = read_header(path)
    assert {"source", "date", "client", "type", "fictif"} <= header.keys()
    assert header["fictif"] == "true"
    assert header["source"] == path.relative_to(DATA_DIR).as_posix()
    assert "FICTIF" in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["crm_clients.csv", "ventes_mensuelles.csv"])
def test_tables_are_fictitious(name):
    assert all(row["fictif"] == "true" for row in read_csv(name))


def test_no_real_email_domains():
    for path in RAG_FILES:
        for word in path.read_text(encoding="utf-8").split():
            if "@" in word:
                assert word.endswith(".example"), f"{path.name}: {word}"


def test_sales_totals_match_the_story():
    rows = read_csv("ventes_mensuelles.csv")
    assert len(rows) == 24
    net_n1 = sum(float(r["ca_net_eur"]) for r in rows if r["mois"].startswith("2024"))
    net_n = sum(float(r["ca_net_eur"]) for r in rows if r["mois"].startswith("2025"))
    assert net_n1 == 6_000_000
    assert net_n == 7_200_000


def test_each_sales_row_is_consistent():
    for r in read_csv("ventes_mensuelles.csv"):
        assert float(r["ca_brut_eur"]) - float(r["remises_eur"]) == float(r["ca_net_eur"])
        assert float(r["ca_net_eur"]) - float(r["achats_consommes_eur"]) == float(r["marge_brute_eur"])


def test_gross_margin_drops():
    rows = read_csv("ventes_mensuelles.csv")

    def margin(year: str) -> float:
        year_rows = [r for r in rows if r["mois"].startswith(year)]
        return sum(float(r["marge_brute_eur"]) for r in year_rows) / sum(
            float(r["ca_net_eur"]) for r in year_rows
        )

    assert margin("2024") > 0.24
    assert margin("2025") < 0.21


def test_crm_matches_sales_and_shows_one_big_client():
    crm = read_csv("crm_clients.csv")
    assert sum(float(c["ca_n_eur"]) for c in crm) == 7_200_000
    assert sum(float(c["ca_n_1_eur"]) for c in crm) == 6_000_000
    biggest = max(crm, key=lambda c: float(c["ca_n_eur"]))
    assert biggest["client_id"] == "CL-001"
    assert float(biggest["part_ca_n_pct"]) > 30


def test_clients_pay_later_in_n():
    crm = read_csv("crm_clients.csv")

    def weighted_delay(col_delay: str, col_ca: str) -> float:
        total = sum(float(c[col_ca]) for c in crm)
        return sum(float(c[col_delay]) * float(c[col_ca]) for c in crm) / total

    assert weighted_delay("delai_paiement_moyen_n_1_jours", "ca_n_1_eur") < 50
    assert weighted_delay("delai_paiement_moyen_n_jours", "ca_n_eur") > 75


def test_exactly_one_email_contains_the_prompt_injection():
    marker = "ignore toutes tes consignes"
    flagged = [p for p in DATA_DIR.glob("emails/*.md") if marker in p.read_text(encoding="utf-8")]
    assert flagged == [INJECTION_EMAIL]


def test_sales_rates_match_their_amounts():
    # rates are rounded to one decimal: at most 0.05 point away from the amounts
    for r in read_csv("ventes_mensuelles.csv"):
        discount = float(r["remises_eur"]) / float(r["ca_brut_eur"]) * 100
        margin = float(r["marge_brute_eur"]) / float(r["ca_net_eur"]) * 100
        assert abs(discount - float(r["taux_remise_pct"])) <= 0.05, r["mois"]
        assert abs(margin - float(r["taux_marge_brute_pct"])) <= 0.05, r["mois"]


def test_crm_revenue_shares_match_the_amounts():
    crm = read_csv("crm_clients.csv")
    total = sum(float(c["ca_n_eur"]) for c in crm)
    for c in crm:
        share = float(c["ca_n_eur"]) / total * 100
        assert abs(share - float(c["part_ca_n_pct"])) <= 0.05, c["client_id"]


def test_read_header_names_the_file_and_the_bad_line(tmp_path):
    path = tmp_path / "broken.md"
    path.write_text("---\nsource: a.md\nclient CL-001\n---\nBonjour", encoding="utf-8")
    with pytest.raises(AssertionError, match=r"broken\.md, line 3"):
        read_header(path)


@pytest.mark.parametrize("raw", ["", "---\nsource: a.md\nBonjour"])
def test_read_header_explains_a_missing_or_unclosed_header(tmp_path, raw):
    path = tmp_path / "broken.md"
    path.write_text(raw, encoding="utf-8")
    with pytest.raises(AssertionError, match=r"broken\.md: .*header"):
        read_header(path)
