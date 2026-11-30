import io
from pathlib import Path

import pytest
from pypdf import PdfWriter
from tools.documents import PdfTextExtractor, UnreadablePdfError

# Dossier data/ à la racine du projet (contient le PDF valide)
DATA_DIR = Path(__file__).parent.parent / "data"


# ---------- Outil : fabriquer un PDF de test ----------
def make_blank_pdf(password=None, algorithm=None):
    """Crée un PDF d'une page blanche (donc sans texte), chiffré si on donne un mot de passe."""
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    if password is not None:
        writer.encrypt(password, algorithm=algorithm)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.fixture
def extractor():
    return PdfTextExtractor()


# ---------- 1. Fichier non PDF ----------
def test_non_pdf_file_is_rejected(extractor):
    with pytest.raises(UnreadablePdfError, match="n'est pas un PDF"):
        extractor.extract_text(b"\x89PNG ceci est une fausse image")


# ---------- 2. PDF corrompu ----------
def test_corrupted_pdf_is_rejected(extractor):
    with pytest.raises(UnreadablePdfError, match="corrompu"):
        extractor.extract_text(b"%PDF-1.4 contenu abime")


# ---------- 3. PDF protégé par mot de passe (RC4 et AES) ----------
def test_rc4_protected_pdf_is_rejected(extractor):
    pdf_bytes = make_blank_pdf(password="secret", algorithm="RC4-128")
    with pytest.raises(UnreadablePdfError, match="mot de passe"):
        extractor.extract_text(pdf_bytes)


def test_aes_protected_pdf_is_rejected(extractor):
    pdf_bytes = make_blank_pdf(password="secret", algorithm="AES-256")
    with pytest.raises(UnreadablePdfError, match="mot de passe"):
        extractor.extract_text(pdf_bytes)


# ---------- 4. PDF sans texte ----------
def test_pdf_without_text_is_rejected(extractor):
    pdf_bytes = make_blank_pdf()
    with pytest.raises(UnreadablePdfError, match="pas de texte lisible"):
        extractor.extract_text(pdf_bytes)


# ---------- 5. PDF valide ----------
def test_valid_pdf_returns_its_text(extractor):
    pdf_bytes = (DATA_DIR / "bilan.pdf").read_bytes()
    text = extractor.extract_text(pdf_bytes)
    # Le libellé ET ses montants doivent être sur la même ligne
    assert "Immobilisations incorporelles 40 000 40 000" in text
    assert "RÉSULTAT NET 192 750 135 000" in text