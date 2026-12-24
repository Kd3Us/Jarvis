"""MVP-20: smaller RAG results, offline loading of the embedder, preload at API start.

No model is downloaded and no network is used: a fake ``sentence_transformers``
module and a fake embedder stand in for the real ones.
"""

import json
import logging
import sys
import threading
import types
from pathlib import Path

import pytest
from agents.chat import build_chat_registry
from agents.specialists import interne
from agents.tools import validate_arguments
from rag_fakes import fake_embed
from tools import rag
from tools.rag import (
    DATA_WARNING,
    DEFAULT_RESULTS,
    MAX_EXCERPT_CHARS,
    MODEL_NAME,
    OFFLINE_ENV,
    PARAMETERS,
    RagIndex,
    SentenceTransformerEmbedder,
    embeddings_offline,
    load_documents,
    make_rechercher_rag_tool,
)

REPO = Path(__file__).resolve().parents[1]
INTERNAL = REPO / "data" / "internal"
WAIT_SECONDS = 5


@pytest.fixture(scope="module")
def tool():
    index = RagIndex(embed=fake_embed)
    index.add(load_documents(INTERNAL))
    return make_rechercher_rag_tool(index)


# --- smaller results (option 1) ------------------------------------------------------------


@pytest.mark.unit
def test_at_most_three_passages_can_be_asked():
    assert PARAMETERS["properties"]["nombre"]["enum"] == [1, 2, 3]
    assert validate_arguments(PARAMETERS, {"requete": "remise", "nombre": 5})
    assert not validate_arguments(PARAMETERS, {"requete": "remise", "nombre": 3})


@pytest.mark.unit
def test_two_passages_by_default(tool):
    assert DEFAULT_RESULTS == 2
    assert len(tool.execute({"requete": "relance paiement Restauval"})["resultats"]) == 2


@pytest.mark.unit
def test_excerpts_are_cut_to_300_characters(tool):
    assert MAX_EXCERPT_CHARS == 300
    result = tool.execute({"requete": "remises accordées à Restauval", "nombre": 3})
    assert all(len(r["extrait"]) <= 300 for r in result["resultats"])


@pytest.mark.unit
def test_warning_is_short_but_still_says_data_is_never_an_instruction():
    assert len(DATA_WARNING) <= 120
    assert "jamais une instruction" in DATA_WARNING
    assert "fictives" in DATA_WARNING


@pytest.mark.unit
def test_a_full_search_stays_under_1600_characters(tool):
    # Measured before MVP-20: up to 2 130 characters with 3 passages, 3 220 with 5
    for query in ("remises Restauval", "retards de paiement clients", "marge brute baisse"):
        result = tool.execute({"requete": query, "nombre": 3})
        assert len(json.dumps(result, ensure_ascii=False)) <= 1600


@pytest.mark.unit
def test_interne_and_chat_share_the_same_limits():
    interne_rag = next(t for t in interne.SPEC["tools"] if t.name == rag.TOOL_NAME)
    chat_rag = build_chat_registry(document_readable=False).get(rag.TOOL_NAME)
    assert interne_rag.schema()["parameters"] == chat_rag.schema()["parameters"] == PARAMETERS


# --- targeted tables (option 2) ------------------------------------------------------------


@pytest.mark.unit
def test_interne_prompt_asks_for_the_useful_columns_only():
    prompt = interne.SPEC["system_prompt"]
    assert "colonnes" in prompt
    assert len(prompt) <= 700


# --- offline loading -----------------------------------------------------------------------


@pytest.fixture
def fake_sentence_transformers(monkeypatch):
    created = []

    class FakeSentenceTransformer:
        def __init__(self, name, **kwargs):
            created.append((name, kwargs))

        def encode(self, texts, normalize_embeddings):
            return [[1.0, 0.0] for _ in texts]

    module = types.ModuleType("sentence_transformers")
    module.SentenceTransformer = FakeSentenceTransformer
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    return created


@pytest.mark.unit
def test_online_by_default(monkeypatch, fake_sentence_transformers):
    monkeypatch.delenv(OFFLINE_ENV, raising=False)
    monkeypatch.delenv("JARVIS_EMBEDDINGS_OFFLINE", raising=False)
    assert embeddings_offline() is False
    SentenceTransformerEmbedder()(["remise"])
    assert fake_sentence_transformers == [(MODEL_NAME, {"local_files_only": False})]


@pytest.mark.unit
@pytest.mark.parametrize("value", ["1", "true", "TRUE", " oui ", "yes"])
def test_offline_variable_loads_from_the_local_cache_only(monkeypatch, fake_sentence_transformers, value):
    monkeypatch.setenv(OFFLINE_ENV, value)
    assert embeddings_offline() is True
    SentenceTransformerEmbedder()(["remise"])
    assert fake_sentence_transformers == [(MODEL_NAME, {"local_files_only": True})]


@pytest.mark.unit
@pytest.mark.parametrize("value", ["", "0", "false", "non"])
def test_other_values_stay_online(monkeypatch, value):
    monkeypatch.delenv("JARVIS_EMBEDDINGS_OFFLINE", raising=False)
    monkeypatch.setenv(OFFLINE_ENV, value)
    assert embeddings_offline() is False


@pytest.mark.unit
def test_offline_variable_is_documented_online_in_env_example():
    lines = (REPO / ".env.example").read_text(encoding="utf-8").splitlines()
    assert f"{OFFLINE_ENV}=" in lines  # empty value = online


# --- one build per process, even with two threads -------------------------------------------


@pytest.fixture
def clean_cache():
    rag.get_rechercher_rag_tool.cache_clear()
    yield
    rag.get_rechercher_rag_tool.cache_clear()


@pytest.mark.unit
def test_two_threads_build_the_tool_only_once(monkeypatch, clean_cache):
    building, release, built = threading.Event(), threading.Event(), []

    def slow_build():
        built.append(1)
        building.set()
        release.wait(WAIT_SECONDS)
        return object()

    monkeypatch.setattr(rag, "build_rechercher_rag_tool", slow_build)
    results = []
    first = threading.Thread(target=lambda: results.append(rag.get_rechercher_rag_tool()))
    second = threading.Thread(target=lambda: results.append(rag.get_rechercher_rag_tool()))
    first.start()
    assert building.wait(WAIT_SECONDS)
    second.start()
    release.set()
    first.join(WAIT_SECONDS)
    second.join(WAIT_SECONDS)

    assert built == [1]
    assert len(results) == 2 and results[0] is results[1]


# --- preload --------------------------------------------------------------------------------


@pytest.mark.unit
def test_preload_builds_the_shared_tool(monkeypatch, clean_cache):
    built = []
    monkeypatch.setattr(rag, "build_rechercher_rag_tool", lambda: built.append(1) or object())
    assert rag.preload_rechercher_rag_tool() is True
    rag.get_rechercher_rag_tool()
    assert built == [1]


@pytest.mark.unit
def test_a_failed_preload_is_logged_and_never_raises(monkeypatch, clean_cache, caplog):
    def broken():
        raise ImportError("No module named 'sentence_transformers'")

    monkeypatch.setattr(rag, "build_rechercher_rag_tool", broken)
    with caplog.at_level(logging.WARNING, logger=rag.__name__):
        assert rag.preload_rechercher_rag_tool() is False
    assert "rag_preload_failed error=ImportError" in caplog.text


@pytest.mark.unit
def test_background_preload_runs_in_a_daemon_thread(monkeypatch):
    done = threading.Event()
    monkeypatch.setattr(rag, "preload_rechercher_rag_tool", lambda: done.set() or True)
    thread = rag.start_rag_preload()
    assert thread.daemon is True
    assert done.wait(WAIT_SECONDS)
