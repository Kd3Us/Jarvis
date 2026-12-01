"""MVP-07, step 1: load the internal text documents for the RAG."""

from pathlib import Path

import pytest
from tools.rag import load_documents, parse_front_matter

INTERNAL = Path(__file__).resolve().parents[1] / "data" / "internal"


@pytest.mark.unit
def test_parse_front_matter_splits_metadata_and_text():
    raw = "---\nsource: emails/a.md\ndate: 2025-01-01\nclient: CL-001\n---\nBonjour\n"
    metadata, text = parse_front_matter(raw)
    assert metadata == {
        "source": "emails/a.md",
        "date": "2025-01-01",
        "client": "CL-001",
    }
    assert text == "Bonjour"


@pytest.mark.unit
def test_parse_front_matter_rejects_a_file_without_metadata():
    with pytest.raises(ValueError):
        parse_front_matter("Bonjour, pas de métadonnées")


@pytest.mark.unit
def test_load_documents_reads_emails_notes_and_ratio_sheet():
    docs = load_documents(INTERNAL)
    assert len(docs) == 24  # 20 emails + 3 notes + interpretation_ratios.md


@pytest.mark.unit
def test_each_document_has_id_text_and_metadata():
    for doc in load_documents(INTERNAL):
        assert doc["id"] == doc["metadata"]["source"]
        assert doc["text"] and not doc["text"].startswith("---")
        assert {"source", "date", "client", "type"} <= doc["metadata"].keys()


@pytest.mark.unit
def test_csv_files_are_not_loaded():
    sources = [doc["id"] for doc in load_documents(INTERNAL)]
    assert not any(source.endswith(".csv") for source in sources)


@pytest.mark.unit
def test_parse_front_matter_rejects_unclosed_metadata():
    with pytest.raises(ValueError, match="non fermées"):
        parse_front_matter("---\nclient: CL-001\nBonjour")


@pytest.mark.unit
def test_parse_front_matter_accepts_trailing_spaces_on_closing_line():
    metadata, text = parse_front_matter("---\nclient: CL-001\n---  \nBonjour")
    assert metadata == {"client": "CL-001"}
    assert text == "Bonjour"


@pytest.mark.unit
def test_parse_front_matter_ignores_blank_lines_in_metadata():
    metadata, _ = parse_front_matter(
        "---\nclient: CL-001\n\ndate: 2025-01-01\n---\nBonjour"
    )
    assert metadata == {"client": "CL-001", "date": "2025-01-01"}


@pytest.mark.unit
def test_load_documents_accepts_a_utf8_bom(tmp_path):
    raw = "---\nsource: notes/a.md\ndate: 2025-01-01\nclient: interne\n---\nBonjour"
    (tmp_path / "a.md").write_text(raw, encoding="utf-8-sig")
    assert [doc["id"] for doc in load_documents(tmp_path)] == ["notes/a.md"]


def write(folder, name, header, text="Bonjour"):
    (folder / name).write_text(f"---\n{header}\n---\n{text}", encoding="utf-8")


@pytest.mark.unit
def test_a_folder_without_documents_gives_a_clear_error(tmp_path):
    with pytest.raises(ValueError, match="Aucun document"):
        load_documents(tmp_path)


@pytest.mark.unit
def test_two_documents_with_the_same_source_are_refused(tmp_path):
    header = "source: emails/a.md\ndate: 2025-01-01\nclient: CL-001"
    write(tmp_path, "a.md", header)
    write(tmp_path, "b.md", header)
    with pytest.raises(ValueError, match=r"a\.md.*b\.md"):
        load_documents(tmp_path)


@pytest.mark.unit
@pytest.mark.parametrize("missing", ["source", "date", "client"])
def test_a_document_missing_a_metadata_key_names_the_file(tmp_path, missing):
    keys = {"source": "emails/a.md", "date": "2025-01-01", "client": "CL-001"}
    del keys[missing]
    write(tmp_path, "a.md", "\n".join(f"{k}: {v}" for k, v in keys.items()))
    with pytest.raises(ValueError, match=rf"a\.md.*{missing}"):
        load_documents(tmp_path)


@pytest.mark.unit
def test_a_malformed_document_names_the_file(tmp_path):
    (tmp_path / "broken.md").write_text("pas de métadonnées", encoding="utf-8")
    with pytest.raises(ValueError, match=r"broken\.md"):
        load_documents(tmp_path)
