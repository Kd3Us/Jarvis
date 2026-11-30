"""MVP-07, step 2: index the documents in ChromaDB and search them.

The tests use a fake embedder (bag of words): no model download, no network.
"""

import hashlib
import math
import re
from pathlib import Path

import pytest
from tools.rag import MAX_EXCERPT_CHARS, RagIndex, load_documents

INTERNAL = Path(__file__).resolve().parents[1] / "data" / "internal"
DIM = 256


def fake_embed(texts: list[str]) -> list[list[float]]:
    """Bag of words hashed into a fixed-size vector, then normalised."""
    vectors = []
    for text in texts:
        vector = [0.0] * DIM
        for word in re.findall(r"\w+", text.lower()):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        vectors.append([v / norm for v in vector])
    return vectors


@pytest.fixture(scope="module")
def index():
    rag = RagIndex(embed=fake_embed)
    rag.add(load_documents(INTERNAL))
    return rag


@pytest.mark.unit
def test_all_documents_are_indexed(index):
    assert index.count() == 24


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
    results = index.search("commande", k=5, client="CL-001")
    assert results
    assert all(result["client"] == "CL-001" for result in results)


@pytest.mark.unit
def test_empty_query_is_rejected(index):
    with pytest.raises(ValueError):
        index.search("   ")
