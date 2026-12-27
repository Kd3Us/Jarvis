"""MVP-07, step 2: index the documents in ChromaDB and search them."""

from pathlib import Path

import pytest
from rag_fakes import fake_embed
from tools.rag import MAX_EXCERPT_CHARS, RagIndex, load_documents

INTERNAL = Path(__file__).resolve().parents[1] / "data" / "internal"


@pytest.fixture(scope="module")
def index():
    rag = RagIndex(embed=fake_embed)
    rag.add(load_documents(INTERNAL))
    return rag


@pytest.mark.unit
def test_all_documents_are_indexed(index):
    # 23 emails and notes, plus the ratio sheet split into 9 sections
    assert index.count() == 23 + 9


@pytest.mark.unit
def test_search_returns_k_results_with_their_source(index):
    results = index.search("relance paiement retard", k=3)
    assert len(results) == 3
    for result in results:
        assert {"source", "date", "client", "extrait", "score"} <= result.keys()
        assert result["source"].endswith(".md")


@pytest.mark.unit
def test_exact_text_comes_first(index):
    doc = load_documents(INTERNAL)[0]
    assert index.search(doc["text"], k=1)[0]["source"] == doc["id"]


@pytest.mark.unit
def test_excerpts_are_short(index):
    for result in index.search("remise", k=5):
        assert len(result["extrait"]) <= MAX_EXCERPT_CHARS


@pytest.mark.unit
def test_search_can_filter_by_client(index):
    results = index.search("Restauval remise", k=5, client="CL-001")
    clients = {result["client"] for result in results}
    assert clients <= {"CL-001", "interne"}
    assert "CL-001" in clients


@pytest.mark.unit
def test_client_filter_keeps_internal_notes_about_that_client(index):
    results = index.search("validation remise Restauval", k=5, client="CL-001")
    sources = [result["source"] for result in results]
    assert "emails/2025-02-27_validation_remise_restauval.md" in sources


@pytest.mark.unit
def test_empty_query_is_rejected(index):
    with pytest.raises(ValueError):
        index.search("   ")


@pytest.mark.unit
def test_two_indexes_do_not_share_documents():
    first = RagIndex(embed=fake_embed)
    first.add(load_documents(INTERNAL)[:2])
    second = RagIndex(embed=fake_embed)
    assert second.count() == 0


@pytest.mark.unit
def test_index_knows_its_clients(index):
    assert {"CL-001", "interne"} <= index.clients


@pytest.mark.unit
def test_a_long_note_is_indexed_section_by_section():
    index = RagIndex(embed=fake_embed)
    documents = load_documents(INTERNAL)
    index.add(documents)
    assert index.count() > len(documents)  # the ratio sheet is split


@pytest.mark.unit
def test_search_finds_a_section_of_the_ratio_sheet_and_cites_it(index):
    results = index.search("créances clients en jours de chiffre d'affaires agrégé", k=5)
    ratio = [r for r in results if r["source"].startswith("interpretation_ratios.md")]
    assert ratio, results
    assert ratio[0]["source"] == (
        "interpretation_ratios.md § Créances clients en jours de CA (agrégé)"
    )
    assert "créances clients / CA TTC" in ratio[0]["extrait"]


@pytest.mark.unit
def test_emails_stay_whole(index):
    results = index.search("relance paiement", k=5)
    assert all(
        "§" not in r["source"] for r in results if r["source"].startswith("emails/")
    )
