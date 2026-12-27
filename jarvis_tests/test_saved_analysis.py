"""Demo fallback: save a successful analysis as JSON and load it back. No network."""

import json

import pytest
from agents.agent import approve
from agents.orchestrator import ORCHESTRATOR_NAME, run_analysis
from agents.saved_analysis import SAVED_NOTICE, load_analysis, save_analysis
from test_agents_orchestrator import (
    BAD_MARGIN,
    RoutedFakeLLM,
    export_tool,
    rate_limit_error,
    record,
    spec,
    text,
    tool_call,
)

ANSWER = "## Ce qui va bien\n- CA en hausse (source).\n## Ce qui va mal\n- Marge (source).\n## Quoi faire\n- Agir."


def successful_analysis(exports):
    # QUA-02: the synthese of this test only asks for the export (constats_minimum 0)
    specs = [spec("bilan"), {**spec("synthese", [export_tool(exports)]), "continuer_apres_constats": True,
                             "constats_minimum": 0}]
    llm = RoutedFakeLLM(specs, orchestrator=[
        tool_call("agent_bilan", call_id="o1", mission="Bilan"),
        tool_call("agent_synthese", call_id="o2", mission="Synthèse"),
        text(ANSWER),
    ], bilan=[record({**BAD_MARGIN, "chiffre": "4 %", "formule": "RN / CA"})],
        synthese=[tool_call("exporter_rapport", call_id="e1", format="pdf"), text("s")])
    return run_analysis("Analyse", llm, specialists=specs), specs


@pytest.mark.integration
def test_a_saved_analysis_loads_back_with_the_same_content(tmp_path):
    result, specs = successful_analysis([])
    path = save_analysis(result, tmp_path / "analyse.json")
    loaded = load_analysis(path, specialists=specs)

    assert loaded.findings == result.findings
    assert loaded.trace == result.trace
    assert (loaded.usage.prompt_tokens, loaded.usage.completion_tokens) == (
        result.usage.prompt_tokens, result.usage.completion_tokens)
    assert loaded.llm_calls == result.llm_calls
    assert loaded.incomplete is False
    assert loaded.error_code == ""
    assert [(p.agent, p.tool.name, p.arguments, p.status) for p in loaded.pending] == [
        ("synthese", "exporter_rapport", {"format": "pdf"}, "en attente")]
    assert ANSWER in loaded.answer


@pytest.mark.integration
def test_a_loaded_analysis_always_says_it_was_saved(tmp_path):
    result, specs = successful_analysis([])
    path = save_analysis(result, tmp_path / "analyse.json")

    data = json.loads(path.read_text(encoding="utf-8"))
    data["answer"] = data["answer"].replace(SAVED_NOTICE, "")   # even if someone edits the file
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    loaded = load_analysis(path, specialists=specs)
    assert SAVED_NOTICE == "Analyse enregistrée"
    assert loaded.answer.lstrip("> *").startswith(SAVED_NOTICE)


@pytest.mark.integration
def test_a_pending_action_of_a_loaded_analysis_can_still_be_approved(tmp_path):
    exports: list[str] = []
    result, specs = successful_analysis(exports)
    loaded = load_analysis(save_analysis(result, tmp_path / "a.json"), specialists=specs)

    approve(loaded.state, 0)
    assert exports == ["pdf"]
    assert loaded.pending[0].status == "approuvée"


@pytest.mark.integration
def test_a_failed_analysis_cannot_be_saved(tmp_path):
    specs = [spec("bilan")]
    failed = run_analysis("Analyse", RoutedFakeLLM(specs, orchestrator=[rate_limit_error()]), specialists=specs)
    with pytest.raises(ValueError):
        save_analysis(failed, tmp_path / "a.json")
    assert not (tmp_path / "a.json").exists()


@pytest.mark.integration
def test_an_incomplete_analysis_cannot_be_saved(tmp_path):
    specs = [spec("bilan")]
    llm = RoutedFakeLLM(specs, orchestrator=[tool_call("agent_bilan", mission="m")], bilan=[text("b")])
    incomplete = run_analysis("Analyse", llm, specialists=specs, max_turns=2)
    with pytest.raises(ValueError):
        save_analysis(incomplete, tmp_path / "a.json")


@pytest.mark.unit
@pytest.mark.parametrize("content", ["pas du json", "[]", '{"answer": "x"}'])
def test_an_unreadable_saved_file_raises_value_error(tmp_path, content):
    path = tmp_path / "a.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        load_analysis(path)


# --- try_orchestrator.py ------------------------------------------------------------------------------


@pytest.mark.integration
def test_try_orchestrator_summary_shows_calls_tokens_per_agent_duration_and_429():
    import try_orchestrator

    result, _ = successful_analysis([])
    lines = "\n".join(try_orchestrator.summary_lines(result, duration_s=83.4, http_429=3))

    assert f"Appels LLM          : {result.llm_calls}" in lines
    assert f"{ORCHESTRATOR_NAME} : 3 appels, 330 tokens" in lines
    assert "bilan : 1 appels, 110 tokens" in lines
    assert "Durée               : 83.4 s" in lines
    assert "Réponses HTTP 429    : 3" in lines
    assert f"Constats            : {len(result.findings)}" in lines


@pytest.mark.integration
def test_try_orchestrator_load_needs_no_key_and_no_network(tmp_path, monkeypatch, capsys):
    import providers.groq_provider
    import try_orchestrator

    def no_network(*args, **kwargs):
        raise AssertionError("no Groq client when loading a saved analysis")

    monkeypatch.setattr(providers.groq_provider, "build_groq_client", no_network)
    monkeypatch.delenv("GROQ_KEY", raising=False)
    result, _ = successful_analysis([])
    path = save_analysis(result, tmp_path / "a.json")

    assert try_orchestrator.main(["--load", str(path)]) == 0
    assert SAVED_NOTICE in capsys.readouterr().out
