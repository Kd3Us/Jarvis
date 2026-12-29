"""UX-06 (D70): « Enregistrer l'analyse » now gives a project file, so the two ways to show it without the API read it too.

They are the plan B of the demo (docs/DEMO.md, section 3): the Streamlit screen and ``try_orchestrator.py --load``. Written before the
code. No model, no network.
"""

import json
from pathlib import Path

import pytest
import try_orchestrator
from agents.project_file import DAMAGED_MESSAGE, loads_any
from agents.saved_analysis import dumps_analysis
from analysis_view import escape_markdown
from test_app import (
    app,
    no_real_client,  # noqa: F401 - autouse fixture
    page_text,
    upload_saved,
)
from test_project_file import EXPORT, application, error_code
from test_saved_analysis import successful_analysis

PROJECT = (Path(__file__).parent / "fixtures" / "echo_project_v1.json").read_bytes()
FINDINGS = [finding["texte"] for finding in json.loads(PROJECT)["analysis"]["findings"]]


def damaged() -> bytes:
    project = json.loads(PROJECT)
    project["balance_sheet"]["currency"] = "somewhere"
    return json.dumps(project).encode("utf-8")


@pytest.mark.unit
def test_a_file_of_either_kind_gives_its_analysis():
    assert [f.texte for f in loads_any(PROJECT).findings] == FINDINGS
    older = successful_analysis([])[0]
    assert [f.texte for f in loads_any(dumps_analysis(older).encode("utf-8")).findings] == [f.texte for f in older.findings]


@pytest.mark.unit
@pytest.mark.parametrize(("data", "message"), [
    (damaged(), DAMAGED_MESSAGE),   # never read as the older kind, with fewer checks
    (b"pas du json", "illisible"),
    (b'{"format": "autre"}', "n'est pas une analyse"),
    (b"\xff\xfe", "utf-8"),
])
def test_another_file_is_refused_with_the_words_of_its_kind(data, message):
    with pytest.raises(ValueError, match=message):
        loads_any(data)


@pytest.mark.integration
def test_the_streamlit_screen_shows_a_project():
    at = upload_saved(app(), PROJECT)
    assert not at.exception and not at.error
    shown = page_text(at)
    assert "Analyse enregistrée" in shown
    assert any(texte[:40] in shown for texte in FINDINGS)


@pytest.mark.integration
def test_the_streamlit_screen_says_that_a_project_is_damaged():
    at = upload_saved(app(), damaged())
    assert [error.value for error in at.error] == [escape_markdown(DAMAGED_MESSAGE)]


@pytest.mark.integration
def test_the_script_reads_a_project(tmp_path, capsys):
    path = tmp_path / "projet_echo.json"
    path.write_bytes(PROJECT)
    assert try_orchestrator.main(["--load", str(path)]) == 0
    assert "Analyse enregistrée" in capsys.readouterr().out


@pytest.mark.contract
def test_an_export_after_the_deletion_says_that_the_analysis_is_gone():
    """The window of the screen shows this message as it is: the analysis was a good one, so « not complete » would be wrong."""
    response = application().get(EXPORT)
    assert (response.status_code, error_code(response)) == (409, "nothing_to_export")
    message = response.json()["error"]["message"]
    assert "effacée" in message and "redémarré" in message and "Relancez-la" in message
