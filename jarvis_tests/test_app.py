"""Lot 2, step 6: the Streamlit analysis screen, run headless with AppTest and a fake provider.

The fake provider is injected through st.session_state["llm"]: no key, no network.
"""

from pathlib import Path

import pytest
from agents.saved_analysis import dumps_analysis
from agents.specialists import ACTIVE_SPECIALISTS
from streamlit.testing.v1 import AppTest
from test_agents_orchestrator import RoutedFakeLLM, record, text, tool_call
from test_saved_analysis import successful_analysis

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "backend" / "app.py")
SAMPLE = (ROOT / "data" / "bilan.pdf").read_bytes()
TIMEOUT = 20


def fake_llm():
    return RoutedFakeLLM(ACTIVE_SPECIALISTS, orchestrator=[
        tool_call("agent_bilan", call_id="o1", mission="Analyse le bilan déposé."),
        tool_call("agent_interne", call_id="o2", mission="Analyse la performance interne."),
        tool_call("agent_synthese", call_id="o3", mission="Actions et export."),
        text("## Ce qui va bien\n- CA en hausse de 14,2 % (bilan.pdf, partie 1/1).\n"
             "## Ce qui va mal\nAucun constat sourcé.\n## Quoi faire\n- Valider l'export."),
    ], bilan=[
        tool_call("lire_document", call_id="b1", nom="bilan.pdf", partie=1),
        record({"type": "bon", "texte": "Le CA progresse de 14,2 %.", "source": "bilan.pdf, partie 1/1"}),
    ], interne=[
        record({"type": "mauvais", "texte": "Client Alpha à 45 % du CA.", "source": "annexe FICTIVE (démo)"}),
    ], synthese=[
        record({"type": "action", "texte": "Exporter le rapport.", "source": "bilan, bilan.pdf"}),
        tool_call("exporter_rapport", call_id="e1", format="markdown"),
        text("Export demandé."),
    ])


def page_text(at) -> str:
    parts = []
    for kind in ("title", "header", "subheader", "markdown", "caption", "info", "warning", "error", "success"):
        parts += [str(element.value) for element in getattr(at, kind)]
    for frame in at.dataframe:
        parts.append(frame.value.to_string())
    return "\n".join(parts)


def app(llm=None):
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    if llm is not None:
        at.session_state["llm"] = llm
    return at.run()


def upload(at, key, name, data, mime):
    next(u for u in at.file_uploader if u.key == key).set_value((name, data, mime))
    return at.run()


@pytest.fixture(autouse=True)
def no_real_client(monkeypatch):
    import providers.groq_provider

    def refuse(api_key=None):
        raise ValueError("GROQ_KEY absente : ajoute-la dans le fichier .env")

    monkeypatch.setattr(providers.groq_provider, "build_groq_client", refuse)


@pytest.mark.integration
def test_the_screen_opens_without_calling_the_model():
    llm = fake_llm()
    at = app(llm)
    assert not at.exception
    assert "Jarvis" in page_text(at)
    assert {u.key for u in at.file_uploader} >= {"documents", "saved"}
    assert llm.calls == []


@pytest.mark.integration
def test_full_journey_on_screen_upload_analyse_sources_fictitious_badge_approve_download():
    llm = fake_llm()
    at = upload(app(llm), "documents", "bilan.pdf", SAMPLE, "application/pdf")
    at.button(key="analyse").click().run()
    assert not at.exception

    shown = page_text(at)
    assert "CA en hausse de 14,2 %" in shown                          # answer
    assert "bilan.pdf, partie 1/1" in shown                            # sourced finding
    assert "FICTIVES" in shown and "interne" in shown                  # fictitious data clearly marked
    assert "lire_document" in shown                                    # trace of agents and tools
    assert not [b for b in at.download_button if b.key == "report"]    # export waits for validation

    at.button(key="approve_0").click().run()
    assert not at.exception
    assert "approuvée" in page_text(at)
    assert [b for b in at.download_button if b.key == "report"]
    assert len([c for c in llm.calls if c["agent"] == "orchestrateur"]) == 4   # analysis not re-run


@pytest.mark.integration
def test_rejecting_the_export_offers_no_report():
    at = upload(app(fake_llm()), "documents", "bilan.pdf", SAMPLE, "application/pdf")
    at.button(key="analyse").click().run()
    at.button(key="reject_0").click().run()
    assert "rejetée" in page_text(at)
    assert not [b for b in at.download_button if b.key == "report"]


@pytest.mark.integration
def test_a_refused_file_shows_a_readable_error_and_calls_no_model():
    llm = fake_llm()
    at = upload(app(llm), "documents", "photo.pdf", b"\x89PNG pas un pdf", "application/pdf")
    assert "n'est pas un PDF" in page_text(at)
    assert llm.calls == []


@pytest.mark.integration
def test_a_missing_key_gives_a_readable_error():
    at = upload(app(), "documents", "bilan.pdf", SAMPLE, "application/pdf")
    at.button(key="analyse").click().run()
    assert not at.exception
    assert "GROQ_KEY absente" in page_text(at)


@pytest.mark.integration
def test_a_saved_analysis_is_shown_with_its_notice_and_no_model_call():
    llm = fake_llm()
    saved, _ = successful_analysis([])
    at = upload(app(llm), "saved", "analyse.json", dumps_analysis(saved).encode("utf-8"), "application/json")
    assert not at.exception
    assert "Analyse enregistrée" in page_text(at)
    assert "Marge nette en baisse" in page_text(at)
    assert llm.calls == []


@pytest.mark.integration
def test_an_unreadable_saved_file_gives_a_readable_error():
    at = upload(app(fake_llm()), "saved", "analyse.json", b"pas du json", "application/json")
    assert not at.exception
    assert "illisible" in page_text(at)
