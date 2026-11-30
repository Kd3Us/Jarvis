"""Control characters in a finding are refused (live run 3: "R\\x0e9duire" for "Réduire"). No network."""

import json

import pytest
from agents.agent import FINDINGS_TOOL_NAME, Agent, RunState
from agents.findings import Finding
from agents.tools import ToolRegistry
from fakes import FakeLLMProvider
from providers.base import LLMResponse, ToolCall

GOOD = {"type": "bon", "texte": "CA en hausse de 13,6 %", "source": "compte de résultat fictif, CA"}
# What the model sent: "\u000e9" instead of "é"
BROKEN = {"type": "action", "texte": "R\x0e9duire le d\x0e9lai", "source": "bilan fictif (d\x0e9mo)"}


def record(*constats, call_id="f1"):
    return LLMResponse(tool_calls=[ToolCall(call_id, FINDINGS_TOOL_NAME, {"constats": list(constats)})])


@pytest.mark.unit
@pytest.mark.parametrize("field", ["texte", "source", "chiffre", "formule"])
@pytest.mark.parametrize("char", ["\x0e", "\x00", "\x1b", "\r", "\x7f"], ids=["SO", "NUL", "ESC", "CR", "DEL"])
def test_a_control_character_in_any_field_is_refused(field, char):
    values = {"type": "bon", "texte": "t", "source": "s", field: f"avant{char}après"}
    with pytest.raises(ValueError) as error:
        Finding(**values)
    message = str(error.value)
    assert field in message
    assert f"U+{ord(char):04X}" in message


@pytest.mark.unit
def test_the_message_tells_the_model_how_to_fix_it():
    with pytest.raises(ValueError) as error:
        Finding(**BROKEN)
    message = str(error.value)
    assert "caractère de contrôle" in message
    assert "accents" in message and "é" in message


@pytest.mark.unit
def test_line_breaks_and_tabs_are_allowed():
    finding = Finding("bon", "ligne 1\nligne 2\tfin", "source\tfictive", chiffre="1\t%", formule="a\nb")
    assert finding.texte == "ligne 1\nligne 2\tfin"


@pytest.mark.integration
def test_one_broken_finding_refuses_the_whole_batch_and_the_model_can_fix_it():
    llm = FakeLLMProvider(replies=[record(GOOD, BROKEN), record(GOOD, {**BROKEN, "texte": "Réduire le délai",
                                                                       "source": "bilan fictif (démo)"})])
    state = RunState()
    Agent("synthese", "p", ToolRegistry(), llm).run("x", state)

    assert len(llm.calls) == 2                       # refused, then corrected (and the run ends there)
    error = next(m for m in llm.calls[1]["messages"] if m["role"] == "tool")["content"]
    assert "U+000E" in json.loads(error)["erreur"]
    assert [f.texte for f in state.findings] == ["CA en hausse de 13,6 %", "Réduire le délai"]
    assert state.trace[0].event == "erreur"
