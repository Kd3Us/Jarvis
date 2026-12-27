"""BEN-01: SIREN and « Entreprise fictive » read from the uploaded PDF by the code (no LLM, no network).

``extraction.document_company.read_document_company`` reuses the metadata reading of the
extraction (``read_metadata``: 9 digits right after the word SIREN). A SIREN is kept only when
it is the only one and passes the Luhn key. The demo balance sheet has no SIREN and says
« Entreprise fictive. »: no Sirene data may be attached to it.
"""

from pathlib import Path

import pytest
from company_fakes import LA_POSTE_SIREN
from extraction.document_company import DocumentCompany, read_document_company
from extraction_fakes import table_line
from pdf_samples import make_text_pdf

BILAN_PDF = Path(__file__).resolve().parents[1] / "data" / "bilan.pdf"
COMPANY = "Société Exemple SAS"
PERIOD = "Comptes annuels - exercices clos le 31/12/2025 (N) et le 31/12/2024 (N-1). Montants en euros."
TABLE = [table_line("Poste", "N (2025)", "N-1 (2024)"), table_line("Disponibilités", "12", "200")]


def pdf(*lines: str) -> bytes:
    return make_text_pdf([[COMPANY, *lines, PERIOD, *TABLE]])


@pytest.mark.unit
def test_the_demo_balance_sheet_has_no_siren_and_says_it_is_fictitious():
    assert read_document_company(BILAN_PDF.read_bytes()) == DocumentCompany(siren=None, fictitious=True)


@pytest.mark.unit
@pytest.mark.parametrize("line", ["SIREN : 356 000 000", "SIREN 356000000", "N° SIREN : 356 000 000"])
def test_an_explicit_siren_is_read(line):
    assert read_document_company(pdf(line)) == DocumentCompany(siren=LA_POSTE_SIREN, fictitious=False)


@pytest.mark.unit
@pytest.mark.parametrize("line", [
    "SIREN : 999 999 999",            # fails the Luhn key
    "Numéro 356 000 000",             # without the word SIREN
    "SIREN : 12345",                  # not 9 digits
])
def test_no_usable_siren(line):
    assert read_document_company(pdf(line)).siren is None


@pytest.mark.unit
def test_two_different_sirens_give_none():
    assert read_document_company(pdf("SIREN : 356 000 000", "SIREN : 552 100 554")).siren is None


@pytest.mark.unit
@pytest.mark.parametrize("line", ["Entreprise fictive.", "ENTREPRISE FICTIVE", "Montants en euros. Entreprise fictive."])
def test_a_document_that_says_it_is_fictitious_is_flagged(line):
    assert read_document_company(pdf(line)).fictitious is True


@pytest.mark.unit
@pytest.mark.parametrize("line", ["Entreprise réelle.", "Fiction et entreprise", "Données fictives de test"])
def test_other_wordings_are_not_the_fictitious_flag(line):
    assert read_document_company(pdf(line)).fictitious is False


@pytest.mark.unit
def test_the_siren_and_the_flag_are_both_read():
    assert read_document_company(pdf("SIREN : 356 000 000", "Entreprise fictive.")) == DocumentCompany(
        siren=LA_POSTE_SIREN, fictitious=True)


@pytest.mark.unit
@pytest.mark.parametrize("data", [b"", b"not a pdf", b"%PDF-1.4 broken"])
def test_an_unreadable_document_gives_nothing_and_never_raises(data):
    assert read_document_company(data) == DocumentCompany(siren=None, fictitious=False)
