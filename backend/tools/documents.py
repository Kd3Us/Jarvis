import io

from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError, PdfReadError


class UnreadablePdfError(Exception):
    """Error raised when the text of a PDF cannot be extracted."""


class PdfTextExtractor:
    PDF_SIGNATURE = b"%PDF"

    def extract_text(self, file_bytes):
        # Only one format is accepted -> PDF
        if not file_bytes.startswith(self.PDF_SIGNATURE):
            raise UnreadablePdfError("Ce fichier n'est pas un PDF. Seul le format PDF est accepté.")

        # Read page by page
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

        # A PDF without any text (e.g. a PDF with only images) raises an error
        if text.strip() == "":
            raise UnreadablePdfError("Ce PDF ne contient pas de texte lisible.")

        return text.strip()
