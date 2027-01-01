"""QUA-06: nothing is exported without an approval, and the user's balance sheet is never written.

Two kinds of proof, for docs/HUMAN_VALIDATION_AUDIT.md:

- the whole path is run (upload, analysis with every tool, chat, approval, report, saved file) while Python itself
  reports every file opened to be written, deleted or renamed, every program started and every address looked up on
  the network: the list must stay empty;
- the source code is read, so that the usual ways to write, to act or to approve make a test fail until someone looks
  at them. It cannot see everything: docs/HUMAN_VALIDATION_AUDIT.md says what.

Fake models, no network. Written before the audit note.
"""

from __future__ import annotations

import ast
import copy
import http.client
import importlib
import json
import os
import sys
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import chromadb  # noqa: F401 - imported here so that loading it is not watched as a part of the path
import pytest
from agents import chat
from agents.agent import FINDINGS_TOOL_NAME
from agents.saved_analysis import save_analysis
from agents.specialists import ACTIVE_SPECIALISTS
from api import create_app
from extraction_fakes import MappingLLM, demo_fields
from fakes import FakeLLMProvider
from fastapi.testclient import TestClient
from rag_fakes import fake_embed
from services.balance_sheet_reader import read_balance_sheet
from test_agents_orchestrator import record, text, tool_call
from test_api import BASE_URL, error_code, no_real_client, post, wait_done  # noqa: F401 - autouse fixture
from test_end_to_end_integration import SAMPLE, PipelineLLM, agents_llm, upload
from test_saved_analysis import successful_analysis
from tools import rag

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
EXPORT = "exporter_rapport"
APPROVE, REJECT = "/api/analysis/pending/0/approve", "/api/analysis/pending/0/reject"
REPORT, SAVED, PROJECT = "/api/analysis/report", "/api/analysis/saved-file", "/api/project/export"

# Every tool a model can call and that runs at once: it reads or computes. A new tool is added here only if it does
# nothing else; otherwise it needs ``requires_confirmation=True``.
READ_ONLY_TOOLS = {"lister_documents", "lire_document", "calculer", "lire_table", "rechercher_rag",
                   "lire_reference_secteur", "lire_activite", FINDINGS_TOOL_NAME}

# Every module that holds an instruction able to write or delete a file, and why it is not a way out
WRITERS = {
    "agents/saved_analysis.py": "save_analysis, called only by try_orchestrator.py --save (a person, a terminal)",
    "make_bilan_pdf.py": "script run by hand: makes the fictitious demo PDF",
    "services/temp_files.py": "temporary files, removed after use; not used by the application today",
    "tools/sector_copy.py": "local copy of the public sector figures, by refresh_sector_ratios.py, run by hand",
    "try_balance_extraction.py": "script run by hand: writes what it read to the .json file named by --output",
}
# The same, for a ticket made at the same time: the module may be there already, or not yet
ANNOUNCED = {
    "services/cited_page.py": "UX-04: a copy of the PDF with a line highlighted, made in memory for the screen of the user",
}


# --- 1. the whole path, watched by Python itself -----------------------------------------------------------------


_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
_OTHER_EVENTS = {"os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.truncate", "os.link", "os.symlink", "os.system",
                 "shutil.copyfile", "shutil.move", "shutil.rmtree", "subprocess.Popen", "tempfile.mkstemp", "tempfile.mkdtemp",
                 "socket.getaddrinfo"}   # the last one: a name looked up on the network, by any library
_watching: list[list[str]] = []


def _audit(event: str, args: tuple) -> None:
    current = _watching[-1:]   # a copy: another thread may write just as the watch ends
    if not current:
        return
    if event == "open":
        path, mode, flags = args
        if (isinstance(mode, str) and any(letter in mode for letter in "wax+")) or (flags or 0) & _WRITE_FLAGS:
            current[0].append(f"open {path} {mode}")
    elif event in _OTHER_EVENTS:
        current[0].append(f"{event} {args[:1]}")


sys.addaudithook(_audit)   # cannot be removed: it does nothing outside ``watched``


@contextmanager
def watched() -> Iterator[list[str]]:
    """Everything any thread writes, deletes, renames or starts while the block runs."""
    seen: list[str] = []
    _watching.append(seen)
    try:
        yield seen
    finally:
        _watching.remove(seen)


@pytest.fixture(autouse=True)
def no_bytecode(monkeypatch):
    """A module imported on first use would be compiled to a .pyc file: not a file of the application."""
    monkeypatch.setattr(sys, "dont_write_bytecode", True)


def test_the_watch_itself_sees_a_write(tmp_path):
    with watched() as seen:
        (tmp_path / "a.txt").write_text("x", encoding="utf-8")
        (tmp_path / "a.txt").unlink()
        (ROOT / "README.md").read_text(encoding="utf-8")
    assert len(seen) == 2 and seen[0].startswith("open") and seen[1].startswith("os.remove")


@pytest.fixture(autouse=True)
def real_search(monkeypatch):
    """The real search on the internal documents, with fake vectors: the real model weighs 470 MB."""
    monkeypatch.setattr(rag, "get_rechercher_rag_tool", lambda: rag.build_rechercher_rag_tool(embed=fake_embed))


@pytest.fixture
def hosts_asked(monkeypatch) -> list[str]:
    """The hosts the path tries to reach. Every request stays blocked, as in all the tests."""
    asked: list[str] = []

    def refuse(request, *_args, **_kwargs):
        asked.append(request.host if isinstance(request, urllib.request.Request | http.client.HTTPConnection) else request)
        raise OSError("network access is blocked during the tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setattr(http.client.HTTPConnection, "connect", refuse)
    return asked


def busy_agents():
    """The four agents, each using its real tools."""
    current = {"type": "mauvais", "texte": "Le ratio de liquidité générale passe de 1,65 à 1,26.",
               "indicator_id": "liquidity.current_ratio"}
    client = {"type": "mauvais", "texte": "Un client pèse 38 % des ventes.", "source": "crm_clients.csv"}
    return agents_llm(
        bilan=[tool_call("lister_documents"), tool_call("lire_document", nom="bilan.pdf"),
               tool_call("calculer", indicator_id="liquidity.current_ratio"), record(current)],
        interne=[tool_call("lire_table", table="crm_clients"), tool_call("rechercher_rag", requete="remises"),
                 tool_call("calculer", formule="7200000/6000000"), record(client)])


class Application:
    """The application on the demo balance sheet, with what it was given kept aside to be compared."""

    def __init__(self) -> None:
        self.data, self.sheets = SAMPLE, []
        questions = [tool_call("lire_document", nom="bilan.pdf"), tool_call("calculer", formule="1+1"), text("Voilà.")]
        chat_llm = FakeLLMProvider([*questions, tool_call("rechercher_rag", requete="remises"), text("Voilà.")])
        self.llm = PipelineLLM(MappingLLM(demo_fields()), busy_agents())
        app = create_app(llm_factory=lambda: self.llm, chat_llm_factory=lambda: chat_llm, sheet_reader=self._read)
        self.client = TestClient(app, base_url=BASE_URL)

    def _read(self, *args, **options):
        reading = read_balance_sheet(*args, **options)
        self.sheets.append((reading.balance_sheet, copy.deepcopy(reading.balance_sheet)))
        return reading

    def analyse(self) -> dict:
        assert upload(self.client, self.data).status_code == 202
        view = wait_done(self.client)
        assert view["status"] == "terminee" and view["result"]["error"] is None
        return view

    def status(self, url: str) -> int:
        return self.client.get(url).status_code


def used_tools(path: Application) -> set[str]:
    """The tools that answered, and the one that was approved."""
    return {step.tool for step in path.client.app.state.session.result.trace if step.event in ("ok", "approuvée")}


@pytest.mark.security
def test_the_whole_path_writes_nothing_and_leaves_the_balance_sheet_as_it_was(hosts_asked):
    with watched() as seen:
        path = Application()
        path.analyse()
        for question in ("Que dit le bilan ?", "Pourquoi ?"):
            assert post(path.client, "/api/analysis/chat", json={"question": question}).status_code == 200
        assert path.status(REPORT) == 403
        assert post(path.client, APPROVE).status_code == 200
        assert path.status(REPORT) == 200
        saved = path.client.get(SAVED).content   # the file now says « approuvée »: it is worth nothing once loaded
        project = path.client.get(PROJECT).content
        tools = used_tools(path)
        for route, content in (("/api/analysis/saved", saved), ("/api/project/import", project)):
            assert post(path.client, route, content=content, headers={"Content-Type": "application/json"}).status_code == 200
            assert path.status(REPORT) == 403
            assert post(path.client, REJECT).status_code == 200
            assert path.status(REPORT) == 403
    assert seen == []
    assert set(hosts_asked) == {"data.economie.gouv.fr"}   # the public sector figures; the models are fake here
    assert json.loads(saved)["pending"][0]["status"] == "approuvée"
    assert {"lister_documents", "lire_document", "calculer", "lire_table", "rechercher_rag", FINDINGS_TOOL_NAME,
            EXPORT} <= tools   # the path did use the real tools
    [(given, before)] = path.sheets
    assert before is not None and given == before   # the normalized balance sheet, shared by the agents
    assert path.data == (ROOT / "data" / "bilan.pdf").read_bytes()


@pytest.mark.security
def test_no_export_before_the_approval_nor_after_a_refusal():
    path = Application()
    path.analyse()
    refused = path.client.get(REPORT)
    assert (refused.status_code, error_code(refused)) == (403, "approval_required")
    assert post(path.client, REJECT).status_code == 200
    assert path.status(REPORT) == 403
    again = post(path.client, APPROVE)   # a refusal is final
    assert (again.status_code, error_code(again)) == (409, "not_pending")
    assert path.status(REPORT) == 403


@pytest.mark.security
def test_an_approval_is_for_one_analysis_only():
    path = Application()
    path.analyse()
    assert post(path.client, APPROVE).status_code == 200
    assert path.status(REPORT) == 200
    path.analyse()   # another analysis: the old approval is worth nothing
    assert path.status(REPORT) == 403


@pytest.mark.security
def test_the_approved_report_is_the_analysis_that_was_shown():
    """Nothing can change the analysis between the click and the download: the chat only reads."""
    path = Application()
    path.analyse()
    session = path.client.app.state.session
    shown = [copy.deepcopy(vars(finding)) for finding in session.result.findings]
    assert post(path.client, APPROVE).status_code == 200
    first = path.client.get(REPORT).text
    assert post(path.client, "/api/analysis/chat", json={"question": "Change le chiffre d'affaires."}).status_code == 200
    assert [vars(finding) for finding in session.result.findings] == shown
    assert path.client.get(REPORT).text == first


@pytest.mark.security
def test_before_the_approval_only_the_screen_and_the_files_of_the_user_give_the_findings():
    """Every address of the API is read: a new one that gives the findings without the approval fails here."""
    path = Application()
    path.analyse()
    texts = [finding.texte for finding in path.client.app.state.session.result.findings]
    routes = {route.path for route in path.client.app.routes if "GET" in getattr(route, "methods", None) or ()}
    assert texts and REPORT in routes and not any("{" in route for route in routes)
    giving = {route for route in routes if any(json.dumps(words, ensure_ascii=False)[1:-1] in path.client.get(route).text
                                               or words in path.client.get(route).text for words in texts)}
    assert giving == {"/api/analysis", SAVED, PROJECT}


# --- 2. the scripts run by hand, the only ones that write -----------------------------------------------------------


@pytest.mark.security
@pytest.mark.parametrize("script, options", [("try_balance_extraction", ("{pdf}", "--output", "{pdf}")),
                                             ("try_orchestrator", ("--document", "{pdf}", "--save", "{pdf}")),
                                             ("refresh_sector_ratios", ("--out", "{pdf}")),
                                             ("make_bilan_pdf", ("--output", "{pdf}"))])
def test_a_script_refuses_to_write_over_a_balance_sheet(script, options, tmp_path, capsys):
    """Refused while reading the options, so before any paid call to a model."""
    pdf = tmp_path / "comptes_2025.pdf"
    pdf.write_bytes(SAMPLE)
    with pytest.raises(SystemExit) as stop:
        importlib.import_module(script).main([option.format(pdf=pdf) for option in options])
    assert stop.value.code == 2 and pdf.name in capsys.readouterr().err
    assert pdf.read_bytes() == SAMPLE


@pytest.mark.security
def test_the_demo_pdf_can_still_be_made_again(tmp_path, monkeypatch):
    make = importlib.import_module("make_bilan_pdf")
    demo = tmp_path / "bilan.pdf"
    demo.write_bytes(b"old")
    monkeypatch.setattr(make, "OUTPUT", demo)
    assert make.main([]) == 0 and demo.read_bytes() == SAMPLE           # its own file
    assert make.main(["--output", str(tmp_path / "new.pdf")]) == 0      # a new file
    assert make.main(["--output", str(tmp_path / "new.pdf"), "--check"]) == 0   # nothing written


@pytest.mark.security
def test_an_analysis_is_only_saved_in_a_json_file(tmp_path):
    result, _specs = successful_analysis([])
    pdf = tmp_path / "bilan.pdf"
    pdf.write_bytes(SAMPLE)
    with pytest.raises(ValueError, match="json"):
        save_analysis(result, pdf)
    assert pdf.read_bytes() == SAMPLE
    assert save_analysis(result, tmp_path / "analyse.JSON").is_file()


# --- 3. the source code: the usual ways out make a test fail ------------------------------------------------------


def sources() -> dict[str, ast.Module]:
    return {file.relative_to(BACKEND).as_posix(): ast.parse(file.read_text(encoding="utf-8"))
            for file in sorted(BACKEND.rglob("*.py"))}


def names_used(tree: ast.Module) -> set[str]:
    """Every name, attribute and imported name of a module."""
    attribute = {ast.Name: "id", ast.Attribute: "attr", ast.alias: "name"}
    return {getattr(node, attribute[type(node)]) for node in ast.walk(tree) if type(node) in attribute}


def dotted(node: ast.AST) -> str:
    """``os.replace`` for the function of a call, ``.unlink`` when its owner is not a plain name."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        owner = node.value.id if isinstance(node.value, ast.Name) else ""
        return f"{owner}.{node.attr}"
    return ""


_WRITING_METHODS = {"write_text", "write_bytes", "unlink", "rmdir", "mkdir", "touch", "rename", "symlink_to", "hardlink_to"}
_WRITING_CALLS = {"os.remove", "os.unlink", "os.replace", "os.rename", "os.rmdir", "os.mkdir", "os.makedirs", "os.fdopen",
                  "os.open", "os.system", "os.popen", "os.truncate"}
_WRITING_MODULES = ("shutil", "subprocess", "tempfile", "smtplib", "ftplib")
_WRITING_NAMES = {"PdfWriter", "FileResponse"}   # pypdf writes a PDF; a file of the disk sent by the API


def _is_a_writing_mode(mode: ast.expr) -> bool:
    if not isinstance(mode, ast.Constant):
        return True   # a mode that cannot be read here may be « w »
    return isinstance(mode.value, str) and set(mode.value) <= set("rwaxbt+") and bool(set(mode.value) & set("wax+"))


def can_write(call: ast.Call) -> bool:
    name = dotted(call.func)
    owner, _, method = name.rpartition(".")
    if name in _WRITING_CALLS or owner in _WRITING_MODULES or method in _WRITING_METHODS | _WRITING_NAMES:
        return True
    if method == "replace":
        return len(call.args) == 1 and not call.keywords   # path.replace(target); a text takes two arguments
    if method != "open" or owner == "wave":   # wave.open(buffer): the voice is made in memory
        return False
    given = call.args[1:2] if owner in ("", "pdfplumber") else call.args[:1]   # open(path, mode), else path.open(mode)
    modes = [*given, *(keyword.value for keyword in call.keywords if keyword.arg == "mode")]
    return any(_is_a_writing_mode(mode) for mode in modes)


def imports_a_writer(node: ast.AST) -> bool:
    """``from shutil import copyfile``: the call would then have no module in front of it."""
    return isinstance(node, ast.ImportFrom) and (
        node.module in _WRITING_MODULES
        or node.module == "os" and any(f"os.{alias.name}" in _WRITING_CALLS for alias in node.names))


@pytest.mark.security
def test_only_known_modules_can_write_a_file():
    found = {name for name, tree in sources().items()
             if any(isinstance(node, ast.Call) and can_write(node) or imports_a_writer(node) for node in ast.walk(tree))}
    assert set(WRITERS) <= found <= {*WRITERS, *ANNOUNCED}


@pytest.mark.parametrize("line, expected", [
    ("open('a', 'w')", True), ("open('a', mode='ab')", True), ("path.open('w')", True), ("path.write_text('x')", True),
    ("os.replace(a, b)", True), ("shutil.copy(a, b)", True), ("Path('a').unlink()", True), ("open('a', 'x')", True),
    ("path.replace(target)", True), ("open('a', mode)", True), ("PdfWriter()", True), ("FileResponse('a.pdf')", True),
    ("open('a')", False), ("open('a', 'rb')", False), ("path.open(encoding='utf-8')", False), ("'a'.replace('a', 'b')", False),
    ("pdfplumber.open('bilan.pdf')", False), ("wave.open(buffer, 'wb')", False), ("path.read_text()", False)])
def test_the_reader_of_the_source_code_recognises_a_write(line, expected):
    call = ast.parse(line, mode="eval").body
    assert isinstance(call, ast.Call) and can_write(call) is expected


@pytest.mark.security
def test_the_application_calls_none_of_them():
    """``api.py`` and ``app.py`` (the two screens) build every file in memory, for a download."""
    names = {"save_analysis", "write_copy", "refresh_copy", "TempFileManager"}
    users = {name for name, tree in sources().items() if name not in WRITERS and names_used(tree) & names}
    assert users == {"refresh_sector_ratios.py", "try_orchestrator.py"}   # two scripts run by hand


def all_tools() -> list[tuple[str, object]]:
    tools = [(spec["name"], tool) for spec in ACTIVE_SPECIALISTS for tool in spec["tools"]]
    registry = chat.build_chat_registry(document_readable=True)
    return tools + [("chat", registry.get(name)) for name in registry.names()]


@pytest.mark.security
def test_every_tool_reads_or_waits_for_an_approval():
    waiting = {(agent, tool.name) for agent, tool in all_tools() if tool.requires_confirmation}
    assert waiting == {("synthese", EXPORT)}
    assert {tool.name for _agent, tool in all_tools() if not tool.requires_confirmation} <= READ_ONLY_TOOLS


@pytest.mark.security
def test_only_a_click_can_approve():
    """``approve`` runs the action. It is used by the route of the button and by the button of Streamlit. The other
    modules define it, define the state « approuvée » or read it, to show it."""
    users = {name for name, tree in sources().items() if names_used(tree) & {"approve", "STATUS_APPROVED"}}
    assert users == {"agents/loop.py", "agents/agent.py", "analysis_v2.py", "analysis_view.py", "api.py", "app.py"}
    runs = [name for name, tree in sources().items() for node in ast.walk(tree)
            if isinstance(node, ast.Call) and ast.unparse(node.func).endswith(".tool.execute")]
    assert runs == ["agents/agent.py"]


@pytest.mark.security
def test_the_api_gives_three_files_and_only_the_report_is_the_export():
    """The two others are the user's own copies of the analysis, asked by a click: no agent can ask for them."""
    attachments = [line for line in (BACKEND / "api.py").read_text(encoding="utf-8").splitlines()
                   if "Content-Disposition" in line]
    assert len(attachments) == 3
    assert "REPORT_FILE_NAME" in attachments[0] and "SAVED_FILE_NAME" in attachments[2]
    assert "PROJECT_FILE_NAME" in attachments[1]
    path = Application()
    path.analyse()
    saved, project = (json.loads(path.client.get(route).content) for route in (SAVED, PROJECT))
    for analysis in (saved, project["analysis"]):
        assert [action["status"] for action in analysis["pending"]] == ["en attente"]
