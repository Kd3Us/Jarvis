"""DAT-13 (D66): the invented data of ``data/internal`` (sales, customers, e-mails) stay in the demo.

The demo is the analysis of ``data/bilan.pdf``. With any other file, no word of these data is in the analysis, in its chat, nor
in what leaves Echo (report, saved analysis, project), even when the models ask for them. Written before the code.
Fake models, no network.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from agents import chat, demo_data
from agents.chat_stream import LiveLLM
from agents.demo_data import is_demo
from agents.documents import load_document
from agents.limits import fictitious_line
from agents.naf_choice import FICTITIOUS_DOCUMENT_LINE
from agents.orchestrator import run_analysis
from agents.saved_analysis import dumps_analysis, loads_analysis
from api import create_app
from extraction_fakes import MappingLLM, demo_fields
from fakes import FakeLLMProvider
from fastapi.testclient import TestClient
from providers.base import LLMResponse, ToolCall, Usage
from rag_fakes import fake_embed
from services.balance_sheet_reader import read_balance_sheet
from test_agents_orchestrator import (
    RoutedFakeLLM,
    record,
    spec,
    text,
    tool_call,
    tool_names,
)
from test_api import BASE_URL, no_real_client, post, wait_done  # noqa: F401 - autouse fixture
from test_app import analysed as streamlit_analysed
from test_app import app, fake_llm, page_text, upload_pdf
from test_chat import analysis, fictitious_analysis
from test_chat_stream import Listener
from test_end_to_end_integration import PipelineLLM, agents_llm, upload
from tools import rag

from model_benchmark.tasks import internal_names

ROOT = Path(__file__).resolve().parents[1]
DEMO = (ROOT / "data" / "bilan.pdf").read_bytes()
LAYOUTS = sorted((ROOT / "jarvis_tests" / "fixtures" / "layouts").glob("*.pdf"))
# The accounts of the demo in another file: Echo reads the same amounts in it, and it is not the demo
USER_PDF = DEMO + b"\n"
INTERNAL = ROOT / "data" / "internal"
FILES = [path for path in INTERNAL.rglob("*") if path.is_file() and path.name != "README.md"]
# What nobody should read about another company: the customers, the names of the files, and words about invented data
INTERNAL_WORDS = sorted({*(name.lower() for name in internal_names()), *(path.stem.lower() for path in FILES),
                         "données internes", "de démonstration"})
# Said to the user when there are some. The models keep one rule about the findings with this mark: here they have none
WARNING = "données fictives"
GREEDY = LLMResponse(text="", usage=Usage(10, 10), tool_calls=[
    ToolCall(id="g1", name="lire_table", arguments={"table": "ventes_mensuelles"}),
    ToolCall(id="g2", name="lire_table", arguments={"table": "crm_clients"}),
    ToolCall(id="g3", name="rechercher_rag", arguments={"requete": "Quintevel"})])


@pytest.fixture(autouse=True)
def real_search(monkeypatch):
    """The real search in the internal documents, with fake vectors: an agent that had it would read them."""
    monkeypatch.setattr(rag, "get_rechercher_rag_tool", lambda: rag.build_rechercher_rag_tool(embed=fake_embed))


def leaks(content: str, *more: str) -> list[str]:
    return [word for word in (*INTERNAL_WORDS, *more) if word in content.lower()]


def read_by(calls: list[dict]) -> str:
    """What the models were given: the prompts, the tasks, the results of the tools, the tools themselves."""
    return json.dumps([[*(m["content"] for m in call["messages"] if m["role"] != "assistant"), call["tools"]]
                       for call in calls], ensure_ascii=False)


def session(data: bytes, *replies: LLMResponse) -> tuple[TestClient, RoutedFakeLLM, FakeLLMProvider]:
    """An analysis through the API: every agent asks for the internal data, then does its work."""
    agents = agents_llm()
    for name in ("bilan", "benchmark", "synthese"):
        agents.scripts[name].insert(0, GREEDY)
    asked = FakeLLMProvider(list(replies) or [text("Réponse.")])
    pipeline = PipelineLLM(MappingLLM(demo_fields()), agents)
    client = TestClient(create_app(llm_factory=lambda: pipeline, chat_llm_factory=lambda: asked,
                                   sheet_reader=read_balance_sheet), base_url=BASE_URL)
    response = upload(client, data)
    assert response.status_code == 202, response.text
    assert wait_done(client)["result"]["error"] is None
    return client, agents, asked


def ask(client: TestClient, question: str = "Qui sont mes clients ?") -> dict:
    response = post(client, "/api/analysis/chat", json={"question": question})
    assert response.status_code == 200, response.text
    return response.json()["answer"]


# --- 1. what the demo is ----------------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_words_to_look_for_are_those_of_the_internal_data():
    assert {"quintevel", "ventes_mensuelles", "crm_clients", "2025-07-08_alerte_encours_quintevel"} <= set(INTERNAL_WORDS)
    assert len(FILES) == 26 and len(LAYOUTS) == 3


@pytest.mark.unit
def test_the_demo_is_the_analysis_of_its_own_file_and_of_no_other():
    assert is_demo([DEMO])
    others = [USER_PDF, DEMO[:-1], bytes(len(DEMO)), b"", *(path.read_bytes() for path in LAYOUTS)]
    assert not any(is_demo([other]) for other in others)
    assert not any(is_demo(files) for other in others for files in ([DEMO, other], [other, DEMO]))


@pytest.mark.unit
def test_a_trial_without_any_document_is_nobodys_balance_sheet():
    assert is_demo([])


@pytest.mark.unit
def test_without_the_file_of_the_demo_there_is_no_demo(monkeypatch, tmp_path):
    monkeypatch.setattr(demo_data, "DEMO_DOCUMENT", tmp_path / "absent.pdf")
    assert not is_demo([DEMO]) and not is_demo([])


# --- 2. the analysis ----------------------------------------------------------------------------------------------


SPECS = [spec("bilan"), {**spec("interne"), "donnees_fictives": True}]


@pytest.mark.integration
@pytest.mark.parametrize("name", ["bilan.pdf", "comptes.pdf"])   # the name of the file proves nothing
def test_the_agents_on_invented_data_do_not_exist_for_another_file(name):
    llm = RoutedFakeLLM(SPECS, orchestrator=[
        tool_call("agent_interne", call_id="o1", mission="Lis les ventes."), text("## Ce qui va bien")],
        interne=[record({"type": "bon", "texte": "Quintevel pèse 38 %.", "source": "crm_clients.csv"})])
    result = run_analysis("Analyse", llm, specialists=SPECS, documents={name: USER_PDF})
    assert tool_names(llm.calls[0]) == ["agent_bilan"]
    assert llm.calls_of("interne") == [] and result.findings == [] and result.fictitious_agents == []
    assert "interne" not in result.answer.lower()   # nor among the agents « Limites » call missing


@pytest.mark.integration
def test_they_work_on_the_file_of_the_demo_whatever_its_name():
    llm = RoutedFakeLLM(SPECS, orchestrator=[
        tool_call("agent_interne", call_id="o1", mission="Lis les ventes."), text("## Ce qui va bien")],
        interne=[record({"type": "bon", "texte": "Quintevel pèse 38 %.", "source": "crm_clients.csv"})])
    result = run_analysis("Analyse", llm, specialists=SPECS, documents={"copie.pdf": DEMO})
    assert tool_names(llm.calls[0]) == ["agent_bilan", "agent_interne"]
    assert [finding.agent for finding in result.findings] == ["interne"] and result.fictitious_agents == ["interne"]


@pytest.mark.security
def test_no_word_of_the_internal_data_in_the_analysis_of_a_user_nor_in_what_leaves_echo():
    client, agents, chat_llm = session(USER_PDF, GREEDY, text("Cette information n'est pas disponible dans l'analyse."))
    assert agents.calls_of("interne") == []
    assert leaks(read_by(agents.calls)) == []

    answer = ask(client)
    assert answer["tools"] == [] and leaks(answer["text"], WARNING) == []
    assert leaks(read_by(chat_llm.calls), WARNING) == []

    assert post(client, "/api/analysis/pending/0/approve").status_code == 200
    routes = ("/api/analysis", "/api/analysis?contract=2", "/api/analysis/chat", "/api/analysis/report",
              "/api/analysis/saved-file", "/api/project/export")
    for route in routes:
        response = client.get(route)
        assert response.status_code == 200, route
        assert leaks(response.text, WARNING) == [], route
    result = client.get("/api/analysis", params={"contract": "2"}).json()["result"]
    assert result["findings"] and result["fictitious_agents"] == [] and result["fictitious_notice"] is None
    assert "fictitious_data" not in {limit["code"] for limit in result["limits"]}


@pytest.mark.integration
def test_the_demo_keeps_its_internal_data():
    client, agents, chat_llm = session(DEMO, GREEDY, text("Quintevel pèse 38 % des ventes."))
    assert agents.calls_of("interne")
    result = client.get("/api/analysis", params={"contract": "2"}).json()["result"]
    assert result["fictitious_agents"] == ["interne"]
    assert [f["fictitious"] for f in result["findings"] if f["agent"] == "interne"] == [True]
    assert result["limits"][-1]["code"] == "fictitious_data"
    answer = ask(client)
    assert answer["tools"] == ["rechercher_rag"] and "quintevel" in read_by(chat_llm.calls).lower()   # the search does work
    assert tool_names(chat_llm.calls[0]) == ["lire_document", "calculer", "rechercher_rag"]
    assert chat_llm.calls[0]["messages"][0]["content"] == chat.CHAT_PROMPT_PATH.read_text(encoding="utf-8")


@pytest.mark.unit
def test_the_two_sentences_that_the_screen_recognises_are_those_of_the_code():
    model = (ROOT / "frontend" / "src" / "report" / "model.ts").read_text(encoding="utf-8")
    for name, sentence in (("FICTITIOUS_START", fictitious_line(["interne"])),
                           ("FICTITIOUS_DOCUMENT_START", FICTITIOUS_DOCUMENT_LINE)):
        start = model.split(f"const {name} = '")[1].split("'")[0]
        assert len(start) > 10 and sentence.startswith(start), name


@pytest.mark.integration
def test_the_fallback_screen_follows_the_same_rule():
    other = upload_pdf(app(fake_llm()), data=USER_PDF)
    other.button(key="analyse").click().run()
    demo, _llm = streamlit_analysed()
    assert "Client Alpha" in page_text(demo) and "Client Alpha" not in page_text(other)
    assert "Trésorerie positive" in page_text(other)
    assert leaks(page_text(other)) == []   # « données fictives » is a word of its fake model


# --- 3. the chat ----------------------------------------------------------------------------------------------------


@pytest.mark.security
@pytest.mark.parametrize("spoken", [False, True])
def test_the_chat_of_a_user_has_no_search_in_the_internal_data_and_does_not_name_it(spoken):
    llm = FakeLLMProvider([tool_call("rechercher_rag", requete="Quintevel"), text("Non disponible.")])
    answer = chat.answer_question("Qui paie en retard ?", analysis(), llm, chat.ChatMemory(),
                                  [load_document("comptes.pdf", USER_PDF)], spoken=spoken)
    assert tool_names(llm.calls[0]) == ["lire_document", "calculer"]
    assert "outil inconnu" in next(m["content"] for m in llm.calls[1]["messages"] if m["role"] == "tool")
    assert answer.text == "Non disponible." and answer.tools == []
    prompt = llm.calls[0]["messages"][0]["content"]
    assert leaks(prompt, WARNING, "rechercher_rag", "fictif", "fictive") == []


@pytest.mark.integration
def test_the_screen_does_not_announce_a_search_that_the_chat_does_not_have():
    listener = Listener()
    llm = LiveLLM(FakeLLMProvider([tool_call("rechercher_rag", requete="Quintevel"), text("Non disponible.")]), listener)
    chat.answer_question("Qui paie en retard ?", analysis(), llm, chat.ChatMemory(), [load_document("comptes.pdf", USER_PDF)])
    assert listener.events == [("restart", []), ("text", "Non disponible.")]


@pytest.mark.integration
def test_the_chat_of_the_demo_searches_even_when_the_orchestrator_did_not_call_the_internal_agent():
    llm = FakeLLMProvider([text("Réponse.")])
    chat.answer_question("Qui paie en retard ?", analysis(), llm, chat.ChatMemory(), [load_document("copie.pdf", DEMO)])
    assert "rechercher_rag" in tool_names(llm.calls[0])


@pytest.mark.unit
def test_the_other_rules_of_the_chat_do_not_change():
    whole, without = (chat.load_chat_prompt(spoken=True, internal_data=known) for known in (True, False))
    kept = without.splitlines()
    changed = [line for line in whole.splitlines() if line not in kept]
    assert len(changed) == 5 and all("rechercher_rag" in line or "démonstration" in line for line in changed)
    assert len(whole.splitlines()) - len(kept) == 3   # three lines leave, two lose a few words
    assert "la partie du document lue avec lire_document, ou « outil calculer »" in without
    assert "garde la source et celle d'une analyse incomplète" not in without   # still a sentence


@pytest.mark.integration
def test_a_reloaded_analysis_searches_the_internal_data_only_if_it_used_them():
    for result, offered in ((fictitious_analysis(), ["calculer", "rechercher_rag"]), (analysis(), ["calculer"])):
        llm = FakeLLMProvider([text("Réponse.")])
        chat.answer_question("Et la marge ?", loads_analysis(dumps_analysis(result)), llm, chat.ChatMemory())
        assert tool_names(llm.calls[0]) == offered
