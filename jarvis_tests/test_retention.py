"""QUA-05: what the user gave to Echo is deleted after 24 hours at most, and the screen can say it.

- the session (text of the PDF, analysis, chat): gone at the hour, really deleted from memory, without waiting for
  a request, whatever the clock of the computer does;
- temporary files left by a crash, cache of the SIREN lookups;
- what the screen gets: the hour of the deletion, the retention and the service the text is sent to.

Fake models, no network, clocks moved by the tests. Written before the implementation (D13).
"""

from __future__ import annotations

import gc
import os
import re
import tempfile
import threading
import time
import weakref
from datetime import UTC, datetime, timedelta
from pathlib import Path

import config
import pytest
from api import create_app
from fakes import FakeLLMProvider
from fastapi.testclient import TestClient
from services import retention
from services.balance_sheet_reader import read_balance_sheet
from services.company_lookup import CompanyLookup
from services.retention import (
    MAX_HOURS,
    Moment,
    RetentionWatch,
    age_seconds,
    retention_seconds,
)
from services.temp_files import TempFileManager, purge_expired_files
from test_agents_orchestrator import text
from test_api import BASE_URL, error_code, no_real_client, post, wait_done  # noqa: F401 - autouse fixture
from test_end_to_end_integration import (
    MappingLLM,
    PipelineLLM,
    agents_llm,
    demo_fields,
    upload,
)

HOUR = 3600.0
CHAT, APPROVE, REPORT = "/api/analysis/chat", "/api/analysis/pending/0/approve", "/api/analysis/report"


class Clock:
    """Both clocks of the computer, moved together or not."""

    def __init__(self) -> None:
        self.wall, self.steady = 1_800_000_000.0, 50_000.0

    def __call__(self) -> Moment:
        return Moment(self.wall, self.steady)

    def forward(self, seconds: float) -> None:
        self.wall += seconds
        self.steady += seconds


@pytest.fixture(autouse=True)
def default_retention(monkeypatch):
    monkeypatch.delenv("ECHO_RETENTION_HOURS", raising=False)


def echo_app(**options):
    """The application on the demo balance sheet, its session on a clock of the test."""
    pipeline = PipelineLLM(MappingLLM(demo_fields()), agents_llm())
    chat = FakeLLMProvider([text("La marge brute est de 20,00 %.")])
    app = create_app(llm_factory=lambda: pipeline, chat_llm_factory=lambda: chat, sheet_reader=read_balance_sheet, **options)
    clock = Clock()
    app.state.session.now = clock
    return app, clock


def analysed():
    app, clock = echo_app()
    client = TestClient(app, base_url=BASE_URL)
    assert upload(client).status_code == 202
    wait_done(client)
    return client, clock


def view(client) -> dict:
    return client.get("/api/analysis").json()


# --- 1. the session ------------------------------------------------------------------------------------------


@pytest.mark.integration
def test_everything_is_there_until_the_last_minute_and_nothing_after():
    client, clock = analysed()
    assert post(client, CHAT, json={"question": "Quelle marge ?"}).status_code == 200
    assert post(client, APPROVE).status_code == 200
    clock.forward(24 * HOUR - 60)
    assert view(client)["result"] is not None and client.get(REPORT).status_code == 200
    assert len(client.get(CHAT).json()["messages"]) == 2
    clock.forward(60)
    after = view(client)
    assert (after["status"], after["result"], after["document"], after["progress"], after["expires_at"]) == (
        "vide", None, None, [], None)
    chat = client.get(CHAT).json()
    assert (chat["available"], chat["messages"], chat["document_readable"]) == (False, [], False)


@pytest.mark.security
@pytest.mark.parametrize(("ask", "status", "code"), [
    (lambda client: client.get(REPORT), 403, "approval_required"),
    (lambda client: client.get("/api/analysis/saved-file"), 409, "nothing_to_save"),
    (lambda client: post(client, CHAT, json={"question": "Quelle marge ?"}), 409, "no_analysis"),
    (lambda client: post(client, APPROVE), 409, "no_analysis"),
], ids=["report", "saved file", "chat", "approval"])
def test_no_route_gives_expired_data_even_as_the_first_request(ask, status, code):
    client, clock = analysed()
    assert post(client, APPROVE).status_code == 200
    clock.forward(24 * HOUR)
    response = ask(client)
    assert (response.status_code, error_code(response)) == (status, code)


@pytest.mark.security
def test_the_data_is_deleted_from_memory_not_only_hidden():
    client, clock = analysed()
    post(client, CHAT, json={"question": "Quelle marge ?"})
    session = client.app.state.session
    kept = {"analysis": weakref.ref(session.result), "state": weakref.ref(session.result.state),
            "finding": weakref.ref(session.result.findings[0]), "text of the PDF": weakref.ref(session.documents[0])}
    assert all(reference() is not None for reference in kept.values())
    clock.forward(24 * HOUR)
    assert session.purge() is True
    gc.collect()
    assert [name for name, reference in kept.items() if reference() is not None] == []
    assert session.memory.display() == [] and session.memory.messages_for_model() == []


@pytest.mark.integration
def test_nobody_needs_to_come_back_for_the_data_to_be_deleted(monkeypatch):
    """The application checks by itself, in a thread started with the server."""
    monkeypatch.setattr(retention, "CHECK_EVERY_S", 0.01)
    app, clock = echo_app()
    with TestClient(app, base_url=BASE_URL) as client:
        assert "echo-retention" in {thread.name for thread in threading.enumerate()}
        upload(client)
        wait_done(client)
        session = app.state.session
        assert session.result is not None
        clock.forward(24 * HOUR)
        deadline = time.monotonic() + 5
        while session.result is not None and time.monotonic() < deadline:   # no request
            time.sleep(0.01)
        assert session.result is None and session.documents == []
    assert "echo-retention" not in {thread.name for thread in threading.enumerate()}


@pytest.mark.unit
def test_the_delay_starts_with_the_data_and_a_question_does_not_extend_it():
    client, clock = analysed()
    clock.forward(23 * HOUR)
    assert post(client, CHAT, json={"question": "Quelle marge ?"}).status_code == 200
    clock.forward(1 * HOUR)
    assert view(client)["status"] == "vide"


@pytest.mark.unit
def test_a_new_analysis_and_a_loaded_one_have_their_own_delay():
    client, clock = analysed()
    saved = client.get("/api/analysis/saved-file").content
    clock.forward(20 * HOUR)
    assert post(client, "/api/analysis/saved", content=saved,
                headers={"Content-Type": "application/json"}).status_code == 200
    clock.forward(20 * HOUR)
    assert view(client)["status"] == "terminee"
    clock.forward(4 * HOUR)
    assert view(client)["status"] == "vide"


@pytest.mark.unit
def test_an_analysis_or_an_answer_in_progress_is_finished_first():
    client, clock = analysed()
    session = client.app.state.session
    session.chat_running = True
    clock.forward(25 * HOUR)
    assert session.purge() is False and view(client)["status"] == "terminee"
    session.end_chat()
    assert session.purge() is True and view(client)["status"] == "vide"
    session.status = "en_cours"
    assert session.purge() is False


@pytest.mark.unit
def test_the_age_is_the_longest_of_the_two_clocks():
    """One clock goes on while the computer sleeps, the other ignores a change of its date."""
    start = Moment(1000.0, 10.0)
    assert age_seconds(start, Moment(1000.0 + 9 * HOUR, 10.0 + HOUR)) == 9 * HOUR         # asleep for 8 hours
    assert age_seconds(start, Moment(1000.0 - 48 * HOUR, 10.0 + 24 * HOUR)) == 24 * HOUR   # date moved back


# --- 2. the setting: shorter if wanted, never longer --------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("value", "hours"), [("", 24), ("1", 1), ("0.5", 0.5), ("24", 24), ("48", 24), ("0", 24), ("-1", 24),
                                              ("nan", 24), ("inf", 24), ("demain", 24)])
def test_the_delay_can_only_be_shorter_than_the_promise(value, hours, monkeypatch):
    monkeypatch.setenv("ECHO_RETENTION_HOURS", value)
    assert retention_seconds() == hours * HOUR
    assert MAX_HOURS == 24


@pytest.mark.unit
def test_a_shorter_delay_is_applied(monkeypatch):
    monkeypatch.setenv("ECHO_RETENTION_HOURS", "1")
    client, clock = analysed()
    clock.forward(HOUR)
    assert view(client)["status"] == "vide"


# --- 3. temporary files and SIREN lookups ----------------------------------------------------------------------------


def aged(path: Path, hours: float) -> Path:
    then = time.time() - hours * HOUR
    os.utime(path, (then, then))
    return path


@pytest.mark.security
def test_a_temporary_file_left_by_a_crash_is_deleted_after_the_delay(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    crashed = TempFileManager()   # never cleaned: what a crash leaves
    old, recent = aged(crashed.create(b"voix", ".wav"), 25), aged(crashed.create(b"voix", ".wav"), 23)
    assert purge_expired_files(24 * HOUR) == 1
    assert not old.exists() and recent.exists()


@pytest.mark.security
def test_the_files_of_the_other_programs_are_never_touched(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    prefix = TempFileManager().create().name[:-8]
    others = [tmp_path / name for name in ("echo_notes.txt", "echo_abcdefgh", "rapport_echo.md", f"{prefix}bilan-du-client.pdf")]
    for other in others:
        aged(Path(other.write_text("x") and other), 48)
    folder = tmp_path / f"{prefix}abcdefgh"
    folder.mkdir()
    aged(folder, 48)
    assert purge_expired_files(24 * HOUR) == 0
    assert all(other.exists() for other in others) and folder.is_dir()


@pytest.mark.unit
def test_a_file_that_cannot_be_deleted_does_not_stop_the_others(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    manager = TempFileManager()
    stuck, other = sorted(aged(manager.create(b"x"), 30) for _ in range(2))
    real_unlink = Path.unlink

    def unlink(self, missing_ok=False):
        if self == stuck:
            raise PermissionError   # Windows: the file is open in another program
        return real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)
    assert purge_expired_files(24 * HOUR) == 1
    assert stuck.exists() and not other.exists()


@pytest.mark.unit
def test_an_expired_lookup_does_not_stay_in_memory():
    now = {"t": 0.0}
    lookup = CompanyLookup(fetch=lambda _siren: None, clock=lambda: now["t"])
    with pytest.raises(Exception, match="introuvable"):
        lookup.lookup("732829320")   # « not found » is cached too: it holds the number typed by the user
    assert lookup.cache_size == 1
    now["t"] = 24 * HOUR - 1
    assert lookup.drop_expired() == 0 and lookup.cache_size == 1
    now["t"] = 24 * HOUR
    assert lookup.drop_expired() == 1 and lookup.cache_size == 0


@pytest.mark.unit
def test_a_check_that_fails_is_reported_and_does_not_stop_the_next_ones(caplog):
    calls = []

    def purge():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("Sorvenac")

    watch = RetentionWatch(purge, every_s=0.005)
    watch.start()
    deadline = time.monotonic() + 5
    while len(calls) < 3 and time.monotonic() < deadline:
        time.sleep(0.005)
    watch.stop()
    done = len(calls)
    assert done >= 3
    assert "retention_check_failed error=RuntimeError" in caplog.text and "Sorvenac" not in caplog.text
    time.sleep(0.05)
    assert len(calls) == done   # stopped for good


# --- 4. what the screen can say -------------------------------------------------------------------------------------------


@pytest.mark.contract
def test_the_view_gives_the_hour_of_the_deletion():
    client, clock = analysed()
    expires = datetime.fromisoformat(view(client)["expires_at"])
    assert expires.utcoffset() == timedelta(0)
    assert expires == datetime.fromtimestamp(clock.wall + 24 * HOUR, UTC)
    assert view(TestClient(create_app(llm_factory=lambda: None), base_url=BASE_URL))["expires_at"] is None


@pytest.mark.contract
@pytest.mark.parametrize(("provider", "name", "host"), [("together", "Together AI", "docs.together.ai"),
                                                       ("groq", "Groq", "console.groq.com")])
def test_the_screen_knows_where_the_text_goes_and_for_how_long_it_is_kept(provider, name, host, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("ECHO_RETENTION_HOURS", "12")
    client = TestClient(create_app(llm_factory=lambda: None), base_url=BASE_URL)
    body = client.get("/api/privacy").json()
    assert body == {"retention_hours": 12.0, "text_provider": body["text_provider"], "voice_provider": body["voice_provider"]}
    assert body["text_provider"]["name"] == name
    assert body["text_provider"]["policy_url"].startswith(f"https://{host}/")
    assert body["voice_provider"]["name"] == "Together AI"   # whatever the provider of the text is


@pytest.mark.contract
def test_an_unknown_provider_does_not_break_the_notice(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "inconnu")
    client = TestClient(create_app(llm_factory=lambda: None), base_url=BASE_URL)
    assert client.get("/api/privacy").json()["text_provider"] is None


@pytest.mark.unit
def test_every_provider_has_its_policy():
    assert set(retention.PROVIDER_POLICIES) == set(config.PROVIDERS)
    page = (Path(__file__).resolve().parents[1] / "docs" / "PRIVACY.md").read_text(encoding="utf-8")
    for policy in retention.PROVIDER_POLICIES.values():
        assert policy["policy_url"] in page


@pytest.mark.unit
def test_the_note_gives_the_delay_of_the_code():
    page = (Path(__file__).resolve().parents[1] / "docs" / "PRIVACY.md").read_text(encoding="utf-8")
    assert re.search(rf"\b{MAX_HOURS:.0f} hours\b", page) and "ECHO_RETENTION_HOURS" in page


# --- 5. at the limits ------------------------------------------------------------------------------------------------


@pytest.mark.unit
def test_a_running_analysis_is_not_deleted():
    client, clock = analysed()
    session = client.app.state.session
    session.status = "en_cours"
    clock.forward(25 * HOUR)
    assert session.purge() is False and session.documents and session.result is not None


@pytest.mark.integration
def test_the_server_also_deletes_the_lookups_and_the_temporary_files(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(retention, "CHECK_EVERY_S", 0.01)
    left = aged(TempFileManager().create(b"voix", ".wav"), 25)
    now = {"t": 0.0}
    lookup = CompanyLookup(fetch=lambda _siren: None, clock=lambda: now["t"])
    with pytest.raises(Exception, match="introuvable"):
        lookup.lookup("732829320")
    now["t"] = 24 * HOUR
    with TestClient(create_app(llm_factory=lambda: None, company_lookup=lookup), base_url=BASE_URL):
        deadline = time.monotonic() + 5
        while (left.exists() or lookup.cache_size) and time.monotonic() < deadline:
            time.sleep(0.01)
    assert not left.exists() and lookup.cache_size == 0


@pytest.mark.security
def test_names_another_program_could_use_are_never_touched(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    others = [aged(Path((tmp_path / n).write_text("x") and tmp_path / n), 48) for n in
              ("echo_session_20261228.log", "echo_session_settings.json", "echo_session_database.db")]
    assert purge_expired_files(24 * HOUR) == 0 and all(o.exists() for o in others)


@pytest.mark.integration
def test_an_answer_that_ends_at_the_hour_is_still_given():
    client, clock = analysed()
    session = client.app.state.session
    real = session.end_chat

    def end():
        clock.forward(24 * HOUR)
        real()
        session.purge()

    session.end_chat = end
    response = post(client, CHAT, json={"question": "Quelle marge ?"})
    assert response.status_code == 200 and view(client)["status"] == "vide"


@pytest.mark.contract
def test_the_hour_of_the_deletion_follows_a_date_set_back():
    client, clock = analysed()
    clock.steady += HOUR
    clock.wall -= 30 * 24 * HOUR
    expires = datetime.fromisoformat(view(client)["expires_at"]).timestamp()
    assert expires - clock.wall == 23 * HOUR
