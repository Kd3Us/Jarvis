"""CTR-03: the project file a user downloads to keep an analysis and load it again.

Schema: docs/schemas/echo_project.v1.schema.json (with CTR-01 and CTR-02 by reference). Guide:
docs/schemas/echo_project.md. Fixture: jarvis_tests/fixtures/echo_project_v1.json, built from the demo
company with a fake model (make_project_fixture.py). The routes that write and read it: test_project_file.py.

What a JSON schema cannot say (dates in order, no text of the PDF in the file, an analysis Echo can really
load) is checked here on the fixture, and each check is tried on a broken copy.
"""

import copy
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from agents.documents import load_document
from agents.loop import STATUS_APPROVED, STATUS_PENDING
from agents.saved_analysis import dumps_analysis, loads_analysis
from jsonschema import Draft202012Validator
from make_project_fixture import build_project
from referencing import Registry, Resource
from test_result_v2 import analysis
from test_saved_analysis import successful_analysis

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "docs" / "schemas"
SCHEMA_FILE = SCHEMAS / "echo_project.v1.schema.json"
GUIDE_FILE = SCHEMAS / "echo_project.md"
FIXTURE_FILE = Path(__file__).resolve().parent / "fixtures" / "echo_project_v1.json"
REFERENCED = ("balance_sheet.schema.json", "analysis_v2.schema.json")
SERVER_COPY = timedelta(hours=24)

ROOT_FIELDS = ("format", "version", "created_at", "expires_at", "not_exported", "balance_sheet",
               "balance_sheet_reason", "analysis", "chat")
NOT_EXPORTED = ["original_pdf", "document_text", "human_decisions"]


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def validator():
    registry = Registry().with_resources([(name, Resource.from_contents(load(SCHEMAS / name))) for name in REFERENCED])
    schema = load(SCHEMA_FILE)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, registry=registry)


@pytest.fixture
def project():
    return load(FIXTURE_FILE)


def errors(validator, data) -> list[str]:
    return [f"{list(e.absolute_path)} {e.message}" for e in validator.iter_errors(data)]


# 1. The fixture ---------------------------------------------------------------------------------


@pytest.mark.contract
def test_the_fixture_follows_the_schema(validator, project):
    assert errors(validator, project) == []
    assert tuple(project) == ROOT_FIELDS


@pytest.mark.contract
def test_every_field_of_the_file_is_required(validator, project):
    for name in ROOT_FIELDS:
        broken = dict(project)
        del broken[name]
        assert errors(validator, broken), name


@pytest.mark.contract
def test_echo_really_loads_the_analysis_of_the_file(project):
    """The analysis part is the saved analysis of Echo: loaded, then written again, it is the same."""
    result = loads_analysis(json.dumps(project["analysis"]))
    assert len(result.findings) == len(project["analysis"]["findings"]) > 0
    assert any(finding.origin == "computed" for finding in result.findings)
    again = json.loads(dumps_analysis(result))
    assert {**again, "saved_at": project["analysis"]["saved_at"]} == project["analysis"]


@pytest.mark.contract
@pytest.mark.parametrize("with_sheet", [True, False], ids=["figures of the code", "figures of the model"])
def test_what_echo_saves_today_fits_the_analysis_part(validator, project, with_sheet):
    """The contract follows the code: a field added to the saved analysis breaks this test."""
    result = analysis() if with_sheet else successful_analysis([])[0]
    saved = json.loads(dumps_analysis(result))
    assert saved["findings"] and saved["trace"]
    assert errors(validator, {**project, "analysis": saved}) == []


@pytest.mark.contract
def test_the_fixture_can_be_built_again(validator):
    project = build_project()
    assert errors(validator, project) == []
    assert tuple(project) == ROOT_FIELDS


# Objects whose keys are free: agent names, and the summary of the arguments of a tool
FREE_KEYS = {"arguments", "usage_by_agent", "calls_by_agent", "constats", "types"}


def objects(data, path=()):
    """``(path, object)`` for each object with fixed keys: the first item of each list is enough."""
    if isinstance(data, list):
        yield from objects(data[0], (*path, 0)) if data else ()
    elif isinstance(data, dict):
        if not path or path[-1] not in FREE_KEYS:
            yield path, data
        if path[-1:] != ("arguments",) and path != ("balance_sheet",):   # CTR-01 has its own tests
            for name, value in data.items():
                yield from objects(value, (*path, name))


@pytest.mark.contract
def test_no_object_of_the_file_can_lose_or_gain_a_key(validator, project):
    """Without ``ctr02``, for example, every computed figure would silently become a figure of the model."""
    found = list(objects(project))
    assert len(found) > 20
    accepted = []
    for path, original in found:
        for name in [*original, "en_plus"]:
            broken = copy.deepcopy(project)
            target = broken
            for step in path:
                target = target[step]
            if name == "en_plus":
                target[name] = 1
            else:
                del target[name]
            if validator.is_valid(broken):   # stops at the first error: hundreds of copies are checked
                accepted.append((*path, name))
    assert accepted == []


# 2. Version -------------------------------------------------------------------------------------


@pytest.mark.contract
@pytest.mark.parametrize("version", [2, 0, -1, "1", 1.5, None, True, [1]])
def test_an_unknown_version_is_refused(validator, project, version):
    project["version"] = version
    assert errors(validator, project)


@pytest.mark.contract
@pytest.mark.parametrize("name", ["echo-analyse-enregistree", "jarvis_project", "Echo-Project", "", None])
def test_another_format_is_refused(validator, project, name):
    project["format"] = name
    assert errors(validator, project)


# 3. What is not in the file -----------------------------------------------------------------------


@pytest.mark.security
def test_the_file_names_what_it_does_not_hold(validator, project):
    assert project["not_exported"] == NOT_EXPORTED
    for wrong in ([], NOT_EXPORTED[:2], [*NOT_EXPORTED, "autre"], list(reversed(NOT_EXPORTED))):
        assert errors(validator, {**project, "not_exported": wrong}), wrong


def document_text_problems(project, pdf_text) -> list[str]:
    """Lines of the PDF found whole in the file, the labels of the balance sheet lines set aside."""
    content = json.dumps(project, ensure_ascii=False)
    lines = [line.strip() for line in pdf_text.splitlines() if len(line.strip()) > 40]
    assert lines, "the demo PDF has long lines"
    return [line for line in lines if line in content]


@pytest.mark.security
def test_neither_the_pdf_nor_its_text_is_in_the_file(project):
    data = (ROOT / "data" / "bilan.pdf").read_bytes()
    text = "\n".join(load_document("bilan.pdf", data).parts)
    assert document_text_problems(project, text) == []
    assert "%PDF" not in FIXTURE_FILE.read_text(encoding="utf-8")
    project["chat"][0]["answer"] = text   # the check above does see a copied text
    assert document_text_problems(project, text)


@pytest.mark.security
@pytest.mark.parametrize("extra", ["document_text", "pdf", "original_pdf", "report", "log"])
def test_no_other_field_is_accepted(validator, project, extra):
    assert errors(validator, {**project, extra: "x"})
    assert errors(validator, {**project, "analysis": {**project["analysis"], extra: "x"}})
    assert errors(validator, {**project, "chat": [{**project["chat"][0], extra: "x"}]})


@pytest.mark.security
def test_an_approval_written_in_the_file_is_not_an_approval(validator, project):
    """Refused by the schema, and without effect if a reader forgot to check it."""
    project["analysis"]["pending"][0].update(status=STATUS_APPROVED, result="{}")
    assert len(errors(validator, project)) == 2
    result = loads_analysis(json.dumps(project["analysis"]))
    assert [action.status for action in result.pending] == [STATUS_PENDING]


# 4. Dates ---------------------------------------------------------------------------------------


def date_problems(project) -> list[str]:
    created = datetime.fromisoformat(project["created_at"])
    expires = datetime.fromisoformat(project["expires_at"])
    problems = []
    if created.utcoffset() != timedelta(0) or expires.utcoffset() != timedelta(0):
        problems.append("dates in UTC")
    if not created < expires <= created + SERVER_COPY:
        problems.append("expires_at within the 24 h after created_at")
    return problems


@pytest.mark.contract
def test_the_dates_are_in_utc_and_in_order(project):
    assert date_problems(project) == []
    created = datetime.fromisoformat(project["created_at"])
    assert created.tzinfo == UTC
    late = {**project, "expires_at": (created + timedelta(hours=25)).isoformat()}
    before = {**project, "expires_at": project["created_at"]}
    assert date_problems(late) and date_problems(before)


@pytest.mark.contract
@pytest.mark.parametrize("name", ["created_at", "expires_at"])
@pytest.mark.parametrize("value", ["27/12/2026 22:30", "2026-12-27", "2026-12-27T21:30:00", "2026-12-27T21:30:00+01:00",
                                   "2026-13-27T21:30:00Z", "2026-12-27T25:30:00Z", 1798400000, None])
def test_a_date_of_another_form_is_refused(validator, project, name, value):
    assert errors(validator, {**project, name: value})


# 5. The balance sheet ----------------------------------------------------------------------------


@pytest.mark.contract
def test_the_balance_sheet_follows_ctr01(validator, project):
    broken = copy.deepcopy(project)
    del broken["balance_sheet"]["balance_sheet"]["assets"]["cash"]
    assert errors(validator, broken)
    broken = copy.deepcopy(project)
    broken["balance_sheet"]["income_statement"]["revenue"]["n"]["value"] = "7 200 000"
    assert errors(validator, broken)


@pytest.mark.contract
def test_a_missing_balance_sheet_always_has_its_reason(validator, project):
    """Never silently absent: no balance sheet without a reason, no reason next to a balance sheet."""
    without = {**project, "balance_sheet": None, "balance_sheet_reason": "no_statement_table"}
    assert errors(validator, without) == []
    assert errors(validator, {**without, "balance_sheet_reason": None})
    assert errors(validator, {**without, "balance_sheet_reason": "parce que"})
    assert errors(validator, {**project, "balance_sheet_reason": "no_statement_table"})


@pytest.mark.contract
def test_the_reasons_are_those_of_the_reader():
    from services.balance_sheet_reader import REASONS

    schema = load(SCHEMA_FILE)
    listed = schema["$defs"]["balance_sheet_reason"]["enum"]
    # not_kept: an analysis loaded from a file saved before this format, whose balance sheet was not kept
    assert listed == [*REASONS, "not_kept"]


# 6. The analysis and the chat ----------------------------------------------------------------------


def _parent(data, path):
    for step in path[:-1]:
        data = data[step]
    return data


def _drop(path):
    def change(data):
        del _parent(data, path)[path[-1]]
    return change


def _put(path, value):
    def change(data):
        _parent(data, path)[path[-1]] = value
    return change


BROKEN = {
    "analysis of another format": _put(("analysis", "format"), "autre"),
    "analysis of another version": _put(("analysis", "version"), 2),
    "analysis without its answer": _drop(("analysis", "answer")),
    "finding without source": _put(("analysis", "findings", 0, "source"), "  "),
    "finding of an unknown type": _put(("analysis", "findings", 0, "type"), "neutre"),
    "computed value without unit": _put(("analysis", "ctr02", "findings", 0, "value"), {"number": 20}),
    "computed value without its inputs": _put(("analysis", "ctr02", "findings", 0, "inputs"), []),
    "formula without a value": _put(("analysis", "ctr02", "findings", 0, "value"), None),
    "unknown limit": _put(("analysis", "ctr02", "limits", 0, "code"), "autre"),
    "unknown status of an action": _put(("analysis", "pending", 0, "status"), "validée"),
    "trace step with an unknown event": _put(("analysis", "trace", 0, "event"), "peut-être"),
    "negative number of tokens": _put(("analysis", "usage", "prompt_tokens"), -1),
    "chat as text": _put(("chat",), "bonjour"),
    "empty question": _put(("chat", 0, "question"), " "),
    "question over the limit of the chat": _put(("chat", 0, "question"), "x" * 1001),
    "answer missing": _drop(("chat", 0, "answer")),
    "tool the chat does not have": _put(("chat", 0, "tools"), ["exporter_rapport"]),
}


@pytest.mark.contract
@pytest.mark.parametrize("name", list(BROKEN))
def test_a_broken_file_is_refused(validator, project, name):
    BROKEN[name](project)
    assert errors(validator, project), name


@pytest.mark.contract
def test_an_empty_chat_is_accepted(validator, project):
    assert errors(validator, {**project, "chat": []}) == []


@pytest.mark.contract
def test_the_limits_of_the_chat_are_those_of_the_code():
    from agents.chat import CHAT_TOOL_NAMES, DISPLAY_EXCHANGES, MAX_QUESTION_CHARS

    schema = load(SCHEMA_FILE)
    exchange = schema["$defs"]["exchange"]["properties"]
    assert exchange["question"]["maxLength"] == MAX_QUESTION_CHARS
    assert tuple(exchange["tools"]["items"]["enum"]) == CHAT_TOOL_NAMES
    assert schema["properties"]["chat"]["maxItems"] == DISPLAY_EXCHANGES


# 7. The guide --------------------------------------------------------------------------------------


@pytest.mark.contract
def test_the_guide_describes_every_field_and_the_rules():
    guide = GUIDE_FILE.read_text(encoding="utf-8")
    for name in ROOT_FIELDS:
        assert f"| `{name}` |" in guide, name
    for name in (*NOT_EXPORTED, *load(SCHEMA_FILE)["$defs"]["balance_sheet_reason"]["enum"]):
        assert f"`{name}`" in guide, name
    assert "## What is not in the file" in guide
    assert "## Unknown version" in guide
    assert "Ce fichier vient d'une autre version d'Echo" in guide   # the messages UX-05 shows
    assert "Ce fichier n'est pas un projet Echo." in guide
