"""CTR-06: saved analyses after the Jarvis -> Echo rename.

A new save writes the Echo format name. Loading accepts the Echo name and the
former Jarvis name (files saved before the rename); anything else is refused.
The names are written out here on purpose: the test must not follow the constant.
"""

import json

import pytest
from agents.saved_analysis import (
    dumps_analysis,
    load_analysis,
    loads_analysis,
    save_analysis,
)
from test_api import client_for, no_real_client, post  # noqa: F401 - autouse fixture: no Groq client, no .env
from test_saved_analysis import successful_analysis

ECHO_FORMAT = "echo-analyse-enregistree"
LEGACY_FORMAT = "jarvis-analyse-enregistree"


def saved_with_format(name: str, version: int = 1) -> tuple[str, list[dict]]:
    """A real saved analysis whose ``format`` (and ``version``) is replaced."""
    result, specs = successful_analysis([])
    data = json.loads(dumps_analysis(result))
    data["format"] = name
    data["version"] = version
    return json.dumps(data, ensure_ascii=False), specs


def content(result) -> tuple:
    return (result.answer, result.findings, result.trace,
            [(p.agent, p.tool.name, p.arguments, p.status) for p in result.pending],
            result.usage.prompt_tokens, result.usage.completion_tokens, result.llm_calls)


# --- writing ----------------------------------------------------------------------------------


@pytest.mark.unit
def test_a_new_save_writes_the_echo_format_name(tmp_path):
    result, _ = successful_analysis([])
    assert json.loads(dumps_analysis(result))["format"] == ECHO_FORMAT
    path = save_analysis(result, tmp_path / "analyse.json")
    assert json.loads(path.read_text(encoding="utf-8"))["format"] == ECHO_FORMAT


# --- reading ----------------------------------------------------------------------------------


@pytest.mark.unit
def test_a_file_in_the_echo_format_loads():
    text, specs = saved_with_format(ECHO_FORMAT)
    assert loads_analysis(text, specialists=specs).findings


@pytest.mark.unit
def test_a_file_in_the_former_jarvis_format_loads_like_the_echo_one(tmp_path):
    result, specs = successful_analysis([])
    data = json.loads(dumps_analysis(result))
    echo_text = json.dumps({**data, "format": ECHO_FORMAT}, ensure_ascii=False)
    path = tmp_path / "ancienne_analyse.json"
    path.write_text(json.dumps({**data, "format": LEGACY_FORMAT}, ensure_ascii=False), encoding="utf-8")

    legacy = load_analysis(path, specialists=specs)
    echo = loads_analysis(echo_text, specialists=specs)
    assert content(legacy) == content(echo)


@pytest.mark.unit
@pytest.mark.parametrize(("name", "version"), [
    ("autre-format", 1),
    ("echo-analyse", 1),
    (ECHO_FORMAT, 2),
    (LEGACY_FORMAT, 2),
])
def test_an_unknown_format_or_version_is_refused(name, version):
    text, specs = saved_with_format(name, version)
    with pytest.raises(ValueError, match="non pris en charge"):
        loads_analysis(text, specialists=specs)


# --- through the API: an old file comes out in the new format ---------------------------------


@pytest.mark.contract
def test_an_old_file_loaded_then_downloaded_comes_out_in_the_echo_format():
    legacy_text, _ = saved_with_format(LEGACY_FORMAT)
    client = client_for()
    response = post(client, "/api/analysis/saved", content=legacy_text.encode("utf-8"),
                    headers={"Content-Type": "application/json"})
    assert response.status_code == 200, response.text

    downloaded = client.get("/api/analysis/saved-file")
    assert downloaded.status_code == 200
    assert json.loads(downloaded.text)["format"] == ECHO_FORMAT
