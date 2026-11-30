import io

from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError, PdfReadError


class UnreadablePdfError(Exception):
    """Erreur levée quand on ne peut pas extraire le texte d'un PDF."""
    pass


class PdfTextExtractor:
    PDF_SIGNATURE = b"%PDF" # stockage du signature binaire du format PDF

    def extract_text(self, file_bytes):
        # On accepte qu'un seul format -> PDF
        if not file_bytes.startswith(self.PDF_SIGNATURE):
            raise UnreadablePdfError("Ce fichier n'est pas un PDF. Seul le format PDF est accepté.")

        # Lire page par page
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            text = ""
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text = text + page_text + "\n"
        except FileNotDecryptedError:
            raise UnreadablePdfError("Ce PDF est protégé par un mot de passe, impossible de le lire.")
        except PdfReadError:
            raise UnreadablePdfError("Ce PDF est corrompu ou endommagé, impossible de le lire.")

        # si y'a PDF mais pas de texte (ex : pdf avec que des images), on lève une erreur
        if text.strip() == "":
            raise UnreadablePdfError("Ce PDF ne contient pas de texte lisible.")

        return text.strip()