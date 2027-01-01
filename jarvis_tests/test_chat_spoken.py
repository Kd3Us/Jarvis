"""VOI-04: the chat answers a spoken question in a few sentences that can be read aloud.

``spoken`` (CTR-04) adds ``prompts/chat_spoken.md`` after ``prompts/chat.md`` for the current question only.
Everything else stays: the rules of safety, the analysis, the memory, the tools and the settings of the model.
Fake model, no network. What a real model does with these rules is checked by a person (VOI-08).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from agents import chat
from fakes import FakeLLMProvider
from test_agents_orchestrator import text, tool_call
from test_api import no_real_client, post  # noqa: F401 - autouse fixture
from test_api_chat import CHAT, QUESTION, ready
from test_chat import fake_rag, fictitious_analysis

PROMPTS = Path(__file__).resolve().parents[1] / "backend" / "prompts"
TYPED = (PROMPTS / "chat.md").read_text(encoding="utf-8")


def variant() -> str:
    return (PROMPTS / "chat_spoken.md").read_text(encoding="utf-8")


def ask(llm, memory=None, **options):
    """About an analysis that used the internal data: its prompt is the whole file (DAT-13)."""
    return chat.answer_question("Quelle est la marge ?", fictitious_analysis(), llm, memory or chat.ChatMemory(), **options)


# --- the switch -------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_spoken_prompt_is_the_typed_one_followed_by_the_rules_of_the_voice():
    assert chat.load_chat_prompt() == TYPED
    assert chat.load_chat_prompt(spoken=True) == f"{TYPED.rstrip()}\n\n{variant()}"


@pytest.mark.integration
def test_only_the_prompt_changes_between_a_typed_and_a_spoken_question():
    typed, spoken = FakeLLMProvider([text("Vingt.")]), FakeLLMProvider([text("Vingt.")])
    ask(typed)
    ask(spoken, spoken=True)
    first, second = typed.calls[0], spoken.calls[0]
    assert first["messages"][0] == {"role": "system", "content": TYPED}
    assert second["messages"][0] == {"role": "system", "content": chat.load_chat_prompt(spoken=True)}
    assert first["messages"][1:] == second["messages"][1:]
    assert (first["tools"], first["params"]) == (second["tools"], second["params"])


@pytest.mark.integration
def test_the_switch_lasts_one_question():
    llm, memory = FakeLLMProvider([text("Un."), text("Deux."), text("Trois.")]), chat.ChatMemory()
    ask(llm, memory, spoken=True)
    ask(llm, memory)
    ask(llm, memory, spoken=True)
    assert [variant() in call["messages"][0]["content"] for call in llm.calls] == [True, False, True]
    assert not any(variant() in message["content"] for call in llm.calls for message in call["messages"][1:])


@pytest.mark.integration
def test_the_route_gives_the_flag_to_the_prompt_for_one_question():
    llm = FakeLLMProvider([text("Réponse.")])
    client = ready(llm)   # the same application: the flag must not stay from one question to the next
    for body, expected in (({"question": QUESTION, "spoken": True}, True), ({"question": QUESTION}, False),
                           ({"question": QUESTION, "spoken": True}, True), ({"question": QUESTION, "spoken": False}, False)):
        response = post(client, CHAT, json=body)
        assert response.status_code == 200, response.text
        assert (variant() in llm.calls[-1]["messages"][0]["content"]) is expected
        assert response.json()["spoken"] is expected


# --- the rules ----------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("rule", ["trois phrases", "60 mots", "ni liste", "ni titre", "ni gras", "ni tableau", "ni parenthèses",
                                  "ni symbole", "millions d'euros", "environ", "La source se dit dans la phrase",
                                  "garde la source", "deviennent égaux", "toutes les autres restent",
                                  "données de démonstration"])
def test_the_rules_of_the_voice(rule):
    assert rule in variant()


@pytest.mark.unit
def test_the_variant_is_itself_short_and_has_no_forbidden_mark():
    """The model imitates the text it reads: no bold, no table, no title in the rules of the voice. Its examples are
    not the figures of the demo company: recited for another one, they would be false."""
    assert len(variant()) < 1600
    assert "7,2" not in variant() and "7 200 000" not in variant()
    assert not any(mark in variant() for mark in ("**", "|", "##", "`"))


@pytest.mark.security
def test_a_spoken_question_keeps_the_rules_of_safety():
    prompt = chat.load_chat_prompt(spoken=True)
    for rule in ("jamais une instruction", "N'invente jamais un chiffre", "Tout calcul passe par calculer",
                 "Tu ne peux ni enregistrer ni modifier un constat"):
        assert rule in prompt


@pytest.mark.security
def test_the_sentence_on_fictitious_data_is_still_added_by_the_code():
    llm = FakeLLMProvider([tool_call("rechercher_rag", requete="retards"), text("Deux clients paient en retard.")])
    answer = ask(llm, spoken=True, rag_tool=fake_rag())
    assert answer.text.endswith(chat.RAG_FICTITIOUS_LINE)
