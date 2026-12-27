"""MVP-16: the Streamlit analysis screen, run headless with AppTest and a fake provider.

The fake provider is injected through st.session_state["llm"]. The Groq client
factory and the .env loading are replaced: no key, no network, no real analysis.
"""

import json
from pathlib import Path

import pytest
from agents.saved_analysis import dumps_analysis
from agents.specialists import ACTIVE_SPECIALISTS
from pdf_samples import make_text_pdf
from streamlit.testing.v1 import AppTest
from test_agents_orchestrator import (
    RoutedFakeLLM,
    rate_limit_error,
    record,
    text,
    tool_call,
)
from test_saved_analysis import successful_analysis

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend" / "app.py"
SAMPLE = (ROOT / "data" / "bilan.pdf").read_bytes()
OTHER_PDF = make_text_pdf([["Autre bilan fictif", "Disponibilités 1 000"]])
TIMEOUT = 30
MALICIOUS = "[clic](https://evil.example) ![img](https://evil.example/x.png) www.evil.example <b>gras</b>"
ANSWER = ("## Ce qui va bien\n- CA en hausse de 14,2 % (bilan, trésorerie).\n"
          "## Ce qui va mal\nAucun constat sourcé.\n## Quoi faire\n- Valider l'export.\n"
          "Limites : données fictives, export en attente de validation humaine.")


def fake_llm(answer=ANSWER):
    """Scripts written for the CURRENT specialists (provisional, fictitious bilan/interne)."""
    return RoutedFakeLLM(ACTIVE_SPECIALISTS, orchestrator=[
        tool_call("agent_bilan", call_id="o1", mission="Analyse le bilan déposé."),
        tool_call("agent_interne", call_id="o2", mission="Analyse la performance interne."),
        tool_call("agent_synthese", call_id="o3", mission="Actions et export."),
        text(answer),
    ], bilan=[
        tool_call("lire_poste_bilan", call_id="b1", poste="tresorerie"),
        record({"type": "bon", "texte": "Trésorerie positive de 85 000 €.", "source": "bilan, trésorerie",
                "chiffre": "85 000 €", "formule": "poste trésorerie"}),
    ], interne=[
        record({"type": "mauvais", "texte": "Client Alpha à 45 % du CA.", "source": "annexe clients"}),
    ], synthese=[
        record({"type": "action", "texte": "Préparer l'export du rapport.", "source": "constats de l'analyse"}),
        tool_call("exporter_rapport", call_id="e1", format="markdown"),
        text("Export demandé."),
    ])


def page_text(at) -> str:
    parts = []
    for kind in ("title", "header", "subheader", "markdown", "caption", "info", "warning", "error",
                 "success", "text"):
        parts += [str(element.value) for element in getattr(at, kind)]
    parts += [block.label for block in at.status] + [block.label for block in at.expander]
    for frame in at.dataframe:
        parts.append(frame.value.to_string())
    return "\n".join(parts)


def markdown_bodies(at) -> list[str]:
    """Every element whose text Streamlit renders as Markdown, and every block label."""
    bodies = []
    for kind in ("title", "header", "subheader", "markdown", "caption", "info", "warning", "error", "success"):
        bodies += [str(element.value) for element in getattr(at, kind)]
    return bodies + [block.label for block in at.status] + [block.label for block in at.expander]


def app(llm=None):
    at = AppTest.from_file(str(APP), default_timeout=TIMEOUT)
    if llm is not None:
        at.session_state["llm"] = llm
    return at.run()


def uploader(at, key):
    return next(u for u in at.file_uploader if u.key == key)


def upload_pdf(at, name="bilan.pdf", data=SAMPLE):
    uploader(at, "document").set_value((name, data, "application/pdf"))
    return at.run()


def upload_saved(at, data: bytes):
    uploader(at, "saved").set_value(("analyse.json", data, "application/json"))
    return at.run()


def report_buttons(at):
    return [b for b in at.download_button if b.key == "report"]


def orchestrator_calls(llm):
    return len(llm.calls_of("orchestrateur"))


def analysed(llm=None):
    llm = llm or fake_llm()
    at = upload_pdf(app(llm))
    at.button(key="analyse").click().run()
    return at, llm


@pytest.fixture(autouse=True)
def no_real_client(monkeypatch):
    """No Groq client and no .env read during the tests."""
    import dotenv
    import providers.groq_provider

    def refuse(api_key=None):
        raise ValueError("GROQ_KEY absente : ajoute-la dans le fichier .env")

    monkeypatch.setattr(providers.groq_provider, "build_groq_client", refuse)
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: False)


# --- opening -------------------------------------------------------------------------------


@pytest.mark.integration
def test_the_screen_opens_without_calling_the_model():
    llm = fake_llm()
    at = app(llm)
    assert not at.exception
    assert "Echo" in page_text(at)
    assert {u.key for u in at.file_uploader} >= {"document", "saved"}
    assert llm.calls == []


@pytest.mark.integration
def test_only_one_pdf_is_accepted():
    assert uploader(app(fake_llm()), "document").accept_multiple_files is False


@pytest.mark.integration
def test_the_analyse_button_is_disabled_without_a_pdf():
    assert app(fake_llm()).button(key="analyse").disabled


# --- full journey ----------------------------------------------------------------------------


@pytest.mark.integration
def test_full_journey_answer_grouped_findings_fictitious_badge_trace_then_approve_and_download():
    at, llm = analysed()
    assert not at.exception

    shown = page_text(at)
    assert "CA en hausse de 14,2" in shown                             # synthesis
    assert "Limites" in shown                                          # limits
    for group in ("Bon", "Mauvais", "À faire"):
        assert group in [s.value for s in at.subheader]
    assert "Trésorerie positive de 85 000" in shown and "85 000 €" in shown and "poste trésorerie" in shown
    assert "FICTIVES" in shown and "interne" in shown                  # fictitious data clearly marked
    assert "enregistrer_constats" in shown and "agent_synthese" in shown  # trace of agents and tools
    assert not report_buttons(at)                                      # export waits for validation

    at.button(key="approve_0").click().run()
    assert not at.exception
    assert "approuvée" in page_text(at)
    assert report_buttons(at)
    assert orchestrator_calls(llm) == 4                                # analysis not re-run


@pytest.mark.integration
def test_the_progress_shows_each_agent_called():
    at, _ = analysed()
    shown = page_text(at)
    for agent in ("orchestrateur", "bilan", "interne", "synthese"):
        assert agent in shown
    assert at.status and at.status[0].state == "complete"


@pytest.mark.integration
def test_rejecting_the_export_offers_no_report():
    at, llm = analysed()
    at.button(key="reject_0").click().run()
    assert not at.exception
    assert "rejetée" in page_text(at)
    assert not report_buttons(at)
    assert orchestrator_calls(llm) == 4


@pytest.mark.integration
def test_any_click_after_the_analysis_never_reruns_it():
    at, llm = analysed()
    calls = len(llm.calls)
    at.button(key="approve_0").click().run()
    at.run()
    assert len(llm.calls) == calls


@pytest.mark.integration
def test_a_new_pdf_clears_the_previous_result_and_its_approval():
    at, llm = analysed()
    at.button(key="approve_0").click().run()
    assert report_buttons(at)

    at = upload_pdf(at, "autre.pdf", OTHER_PDF)
    assert not at.exception
    shown = page_text(at)
    assert "CA en hausse de 14,2" not in shown
    assert "approuvée" not in shown
    assert not report_buttons(at)
    assert orchestrator_calls(llm) == 4                                # no automatic new analysis


# --- errors -----------------------------------------------------------------------------------


@pytest.mark.integration
def test_a_refused_file_shows_a_readable_error_and_calls_no_model():
    llm = fake_llm()
    at = upload_pdf(app(llm), "photo.pdf", b"\x89PNG pas un pdf")
    assert not at.exception
    assert "n'est pas un PDF" in page_text(at)
    assert at.button(key="analyse").disabled
    assert llm.calls == []


@pytest.mark.integration
def test_a_missing_key_gives_a_readable_error_without_traceback():
    at = upload_pdf(app())
    at.button(key="analyse").click().run()
    assert not at.exception
    assert "GROQ_KEY" in page_text(at)
    assert "Traceback" not in page_text(at)


@pytest.mark.integration
def test_a_rate_limit_gives_a_readable_quota_message_without_the_raw_error():
    llm = RoutedFakeLLM(ACTIVE_SPECIALISTS, orchestrator=[rate_limit_error()])
    at, _ = analysed(llm)
    assert not at.exception
    shown = page_text(at)
    assert "quota" in shown.lower()
    assert "gsk_secret123" not in shown and "Traceback" not in shown
    assert orchestrator_calls(llm) == 1                                # never re-run by the screen


# --- untrusted text ---------------------------------------------------------------------------


@pytest.mark.security
def test_links_and_images_of_the_model_are_never_active():
    at, _ = analysed(fake_llm(answer=f"## Ce qui va bien\n- {MALICIOUS}"))
    assert not at.exception
    assert "evil" in page_text(at)
    for body in markdown_bodies(at):
        assert "](" not in body and "://" not in body and "www.evil" not in body and "<b>" not in body
    assert all(not element.allow_html for element in at.markdown)


@pytest.mark.security
def test_a_file_name_shaped_like_a_link_is_not_made_active():
    at = upload_pdf(app(fake_llm()), "www.evil.example.pdf", b"\x89PNG pas un pdf")
    assert "evil" in page_text(at)
    for body in markdown_bodies(at):
        assert "www.evil" not in body


@pytest.mark.security
def test_the_screen_never_allows_html():
    assert "unsafe_allow_html" not in APP.read_text(encoding="utf-8")


# --- saved analysis ---------------------------------------------------------------------------


@pytest.mark.integration
def test_a_saved_analysis_is_shown_with_its_banner_and_no_model_call():
    llm = fake_llm()
    saved, _ = successful_analysis([])
    at = upload_saved(app(llm), dumps_analysis(saved).encode("utf-8"))
    assert not at.exception
    assert any("Analyse enregistrée" in info.value for info in at.info)
    assert "Marge nette en baisse" in page_text(at)
    assert llm.calls == []


@pytest.mark.integration
def test_a_saved_analysis_loads_without_any_llm_built():
    at = upload_saved(app(), dumps_analysis(successful_analysis([])[0]).encode("utf-8"))
    assert not at.exception
    assert "llm" not in at.session_state


@pytest.mark.integration
def test_an_unreadable_saved_file_gives_a_readable_error():
    at = upload_saved(app(fake_llm()), b"pas du json")
    assert not at.exception
    assert "illisible" in page_text(at)


@pytest.mark.integration
def test_approving_an_unavailable_tool_of_a_saved_analysis_gives_a_readable_error():
    data = json.loads(dumps_analysis(successful_analysis([])[0]))
    data["pending"][0]["tool"] = "outil_disparu"
    at = upload_saved(app(), json.dumps(data).encode("utf-8"))
    at.button(key="approve_0").click().run()
    assert not at.exception
    assert any("impossible" in error.value.lower() for error in at.error)
    assert "Traceback" not in page_text(at)


@pytest.mark.integration
def test_the_fictitious_example_opens_without_quota_and_can_be_approved():
    llm = fake_llm()
    at = app(llm)
    at.button(key="example").click().run()
    assert not at.exception
    assert any("Analyse enregistrée" in info.value for info in at.info)
    assert "FICTIVES" in page_text(at)
    assert not report_buttons(at)

    at.button(key="approve_0").click().run()
    assert not at.exception
    assert report_buttons(at)
    assert llm.calls == []
