"""MVP-07, step 4: the real multilingual embedder and the ready-to-use tool.

No model is downloaded here: a fake model stands in for sentence-transformers.
"""

import pytest
from rag_fakes import fake_embed
from tools import rag
from tools.rag import MODEL_NAME, SentenceTransformerEmbedder, build_rechercher_rag_tool


class FakeModel:
    def __init__(self):
        self.calls = []

    def encode(self, texts, normalize_embeddings):
        self.calls.append((list(texts), normalize_embeddings))
        return [[1.0, 0.0] for _ in texts]


@pytest.mark.unit
def test_model_is_multilingual():
    assert "multilingual" in MODEL_NAME


@pytest.mark.unit
def test_model_is_not_loaded_at_creation():
    embedder = SentenceTransformerEmbedder()
    assert embedder.model is None


@pytest.mark.unit
def test_embedder_returns_one_normalised_vector_per_text():
    model = FakeModel()
    vectors = SentenceTransformerEmbedder(model=model)(["remise", "paiement"])
    assert vectors == [[1.0, 0.0], [1.0, 0.0]]
    assert model.calls == [(["remise", "paiement"], True)]


@pytest.mark.unit
def test_build_tool_indexes_the_internal_data():
    tool = build_rechercher_rag_tool(embed=fake_embed)
    result = tool.execute({"requete": "relance paiement"})
    assert tool.name == "rechercher_rag"
    assert result["resultats"]


@pytest.mark.unit
def test_ready_tool_is_built_once(monkeypatch):
    monkeypatch.setattr(rag, "SentenceTransformerEmbedder", lambda: fake_embed)
    rag.get_rechercher_rag_tool.cache_clear()
    try:
        assert rag.get_rechercher_rag_tool() is rag.get_rechercher_rag_tool()
    finally:
        rag.get_rechercher_rag_tool.cache_clear()


@pytest.mark.unit
def test_lazy_tool_builds_nothing_until_the_first_search(monkeypatch):
    built = []

    def build_once():
        built.append(1)
        return build_rechercher_rag_tool(embed=fake_embed)

    monkeypatch.setattr(rag, "get_rechercher_rag_tool", build_once)
    lazy = rag.make_lazy_rechercher_rag_tool()
    assert built == []
    assert lazy.schema() == build_rechercher_rag_tool(embed=fake_embed).schema()
    assert lazy.execute({"requete": "relance paiement"})["resultats"]
    assert built == [1]
