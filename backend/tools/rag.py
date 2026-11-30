"""RAG over the internal text documents (emails, notes, ratio sheet).

Step 1: load each Markdown file as one document with its metadata.
Tabular data (CSV) is not loaded here: it goes through ``lire_table``.
"""

from __future__ import annotations

from pathlib import Path

FRONT_MATTER = "---"


def parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    """Split a Markdown file into its metadata and its text.

    >>> parse_front_matter("---\\nclient: CL-001\\n---\\nBonjour")
    ({'client': 'CL-001'}, 'Bonjour')
    """
    lines = raw.strip().splitlines()
    if not lines or lines[0].strip() != FRONT_MATTER:
        raise ValueError("Document sans métadonnées (front matter manquant).")
    end = lines.index(FRONT_MATTER, 1)
    metadata = {}
    for line in lines[1:end]:
        key, _, value = line.partition(":")
        metadata[key.strip()] = value.strip()
    text = "\n".join(lines[end + 1 :]).strip()
    return metadata, text


def load_documents(root: Path) -> list[dict]:
    """Load every Markdown file under ``root`` as one document."""
    documents = []
    for path in sorted(Path(root).rglob("*.md")):
        if path.name == "README.md":
            continue
        metadata, text = parse_front_matter(path.read_text(encoding="utf-8"))
        documents.append({"id": metadata["source"], "text": text, "metadata": metadata})
    return documents
