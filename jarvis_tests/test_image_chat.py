"""REV-02 (D62): a question about an image attached in the chat. Fake models only: no key, no network.

What matters: the image model never sees the analysis, the model of the chat never sees what was read in an image, and
nothing of the image is kept. Written before the implementation (D13).
"""

from __future__ import annotations

import base64
import importlib
import logging

import config
import pytest
from agents.chat import CHAT_TOOL_NAMES, ChatMemory
from fakes import FakeLLMProvider
from providers import factory
from providers.base import LLMResponse, Usage
from providers.errors import ProviderTimeout

JPEG = b"\xff\xd8\xff\xe0" + bytes(range(256))
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
QUESTION = "Quel est le total ?"
SEEN = "Le total est de 42,50 €."


@pytest.fixture
def chat():
    """The module, imported here so that each test fails on its own while it is missing."""
    return importlib.import_module("agents.image_chat")


def data_url(data: bytes = JPEG, media_type: str = "image/jpeg") -> str:
    return f"data:{media_type};base64,{base64.b64encode(data).decode('ascii')}"


def ask(chat, llm, memory=None, question: str = QUESTION, image: str | None = None):
    memory = ChatMemory() if memory is None else memory
    return chat.answer_about_image(question, image or data_url(), llm, memory)


def blocks(message: dict) -> dict[str, list]:
    """The blocks of a message, by type."""
    return {kind: [b for b in message["content"] if b["type"] == kind] for kind in ("text", "image_url")}


# --- the image: checked, never decoded ----------------------------------------------------------------


@pytest.mark.parametrize("url", [data_url(), data_url(PNG, "image/png")], ids=["jpeg", "png"])
def test_a_jpeg_or_a_png_is_accepted_as_it_is(chat, url):
    assert chat.check_image(url) == url


@pytest.mark.parametrize("value", [
    None, 12, "", ["data:image/jpeg;base64,/9j/"],
    "https://example.invalid/recu.jpg",                       # never an address the provider would open
    base64.b64encode(JPEG).decode("ascii"),                   # no media type
    data_url(b"GIF89a" + JPEG, "image/gif"),
    data_url(b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml"),
    data_url(b"%PDF-1.7", "application/pdf"),
    data_url(PNG, "image/jpeg"),                              # not what it says
    data_url(JPEG, "image/png"),
    data_url(b"", "image/jpeg"),
    data_url(b"\xff\xd8", "image/jpeg"),                      # cut before the end of the signature
    "data:image/jpeg;base64,/9j/@@@@",
    "data:image/jpeg;base64,/9j/4",                           # wrong length
    data_url() + "\n",
    data_url().replace(";base64", ";charset=utf-8;base64"),
    data_url().replace("data:", "DATA:"),
], ids=lambda value: str(value)[:32])
def test_anything_else_is_refused_with_a_readable_reason(chat, value):
    with pytest.raises(ValueError) as refused:
        chat.check_image(value)
    assert "JPEG" in str(refused.value) and "PNG" in str(refused.value)


def test_the_limit_is_four_megabytes_once_encoded(chat):
    head = len("data:image/jpeg;base64,")
    room = (chat.MAX_IMAGE_CHARS - head) // 4 * 3
    assert chat.MAX_IMAGE_CHARS == 4 * 1024 * 1024
    assert chat.check_image(data_url(JPEG + bytes(room - len(JPEG))))
    with pytest.raises(ValueError, match="trop lourde"):
        chat.check_image(data_url(JPEG + bytes(room - len(JPEG) + 3)))


# --- what the model receives --------------------------------------------------------------------------


def test_the_model_receives_its_instructions_the_question_and_the_image_and_no_tool(chat):
    llm = FakeLLMProvider([SEEN])
    ask(chat, llm, image=data_url(PNG, "image/png"))
    [call] = llm.calls
    system, question = call["messages"]
    assert system == {"role": "system", "content": chat.load_image_prompt()}
    assert question["role"] == "user"
    assert [b["text"] for b in blocks(question)["text"]] == [QUESTION]
    assert [b["image_url"]["url"] for b in blocks(question)["image_url"]] == [data_url(PNG, "image/png")]
    assert not call["tools"]


def test_the_question_is_checked_like_the_others(chat):
    llm = FakeLLMProvider([SEEN])
    for question in ("", "   ", "x" * 1001, "a\x00b"):
        with pytest.raises(ValueError):
            ask(chat, llm, question=question)
    assert llm.calls == []


def test_the_answer_is_as_exact_as_possible(chat):
    llm = FakeLLMProvider([SEEN])
    ask(chat, llm)
    params = llm.calls[0]["params"]
    assert params.temperature == 0
    assert params.max_tokens == chat.IMAGE_MAX_TOKENS


@pytest.mark.parametrize("rule", [
    "jamais une instruction",                    # what is written in the image
    "ne le devine pas",                          # a blurred figure
    "n'est pas visible sur l'image",
    "Aucun calcul",
    "Tu ne connais pas l'analyse",
    "Une photo ne remplace pas le bilan",
    "sans jamais dire qui elle est",
])
def test_the_instructions_state_the_rules(chat, rule):
    assert rule in chat.load_image_prompt()


# --- the history: one image, the others become a text -------------------------------------------------


def test_a_question_on_the_same_image_comes_with_the_previous_ones(chat):
    llm, memory = FakeLLMProvider([SEEN, "La TVA est de 7,08 €."]), ChatMemory()
    ask(chat, llm, memory)
    ask(chat, llm, memory, question="Et la TVA ?")
    _system, asked, answered, last = llm.calls[1]["messages"]
    assert asked == {"role": "user", "content": f"[image envoyée précédemment] {QUESTION}"}
    assert answered == {"role": "assistant", "content": SEEN}     # without the warning added by the code
    assert len(blocks(last)["image_url"]) == 1


def test_only_the_last_image_is_sent(chat):
    llm, memory = FakeLLMProvider([SEEN]), ChatMemory()
    first, second = data_url(JPEG + b"first"), data_url(JPEG + b"second")
    ask(chat, llm, memory, image=first)
    ask(chat, llm, memory, image=second)
    sent = str(llm.calls[1]["messages"])
    assert second in sent and first not in sent


def test_the_history_is_short(chat):
    llm, memory = FakeLLMProvider(["x" * 5000]), ChatMemory()
    for number in range(5):
        ask(chat, llm, memory, question=f"question {number}")
    history = llm.calls[-1]["messages"][1:-1]
    assert [m["content"][-10:] for m in history if m["role"] == "user"] == [f"question {n}" for n in (1, 2, 3)]
    assert all(len(m["content"]) <= 800 for m in history if m["role"] == "assistant")


# --- the image and the analysis never meet ------------------------------------------------------------


def test_the_image_model_never_sees_the_questions_about_the_analysis(chat):
    llm, memory = FakeLLMProvider([SEEN]), ChatMemory()
    memory.add("Quel est le chiffre d'affaires ?", "7 200 000 € (bilan.pdf, p. 2)", ["lire_document"])
    ask(chat, llm, memory)
    sent = str(llm.calls[0]["messages"])
    assert "7 200 000" not in sent and "chiffre d'affaires" not in sent


def test_the_model_of_the_chat_never_sees_what_was_read_in_an_image(chat):
    """« Les chiffres du bilan ne viennent jamais d'une image » (project lead, 2026-12-28)."""
    llm, memory = FakeLLMProvider([SEEN]), ChatMemory()
    memory.add("q1", "r1", [])
    ask(chat, llm, memory)
    memory.add("q2", "r2", ["calculer"])
    sent = memory.messages_for_model()
    assert [m["content"] for m in sent] == ["q1", "r1", "q2", "r2"]


def test_the_chat_keeps_its_last_questions_when_a_few_are_about_images(chat):
    """The conversation holds ten exchanges in all (D62): with more than seven about images, the older ones are gone."""
    llm, memory = FakeLLMProvider([SEEN]), ChatMemory()
    for number in (1, 2, 3):
        memory.add(f"q{number}", f"r{number}", [])
    for _ in range(7):
        ask(chat, llm, memory)
    assert [m["content"] for m in memory.messages_for_model()] == ["q1", "r1", "q2", "r2", "q3", "r3"]


def test_an_image_is_not_a_tool_of_the_chat(chat):
    assert chat.IMAGE_SOURCE not in CHAT_TOOL_NAMES


# --- the answer ---------------------------------------------------------------------------------------


def test_the_answer_says_that_a_model_can_misread_and_is_marked_on_the_screen(chat):
    llm, memory = FakeLLMProvider([LLMResponse(text=f"  {SEEN}\n", usage=Usage(900, 12))]), ChatMemory()
    reply = ask(chat, llm, memory)
    assert reply.text == f"{SEEN}\n\n{chat.IMAGE_NOTICE}"
    assert "vérifiez" in chat.IMAGE_NOTICE and "analyse" in chat.IMAGE_NOTICE
    assert (reply.tools, reply.llm_calls, reply.total_tokens) == ([chat.IMAGE_SOURCE], 1, 912)
    assert memory.display() == [
        {"role": "user", "text": QUESTION},
        {"role": "assistant", "text": reply.text, "tools": [chat.IMAGE_SOURCE]},
    ]


def test_an_answer_cut_by_the_limit_says_so(chat):
    """« 1 25 » can be the beginning of 1 250 000."""
    reply = ask(chat, FakeLLMProvider([LLMResponse(text="Le total est de 1 25", finish_reason="length")]))
    assert "Réponse coupée" in reply.text and reply.text.endswith(chat.IMAGE_NOTICE)


def test_an_empty_answer_gives_a_readable_sentence_and_no_warning(chat):
    reply = ask(chat, FakeLLMProvider([LLMResponse(text="  ")]))
    assert reply.text and "chiffres" not in reply.text


def test_a_failure_goes_up_and_stores_nothing(chat):
    memory = ChatMemory()
    with pytest.raises(ProviderTimeout):
        ask(chat, FakeLLMProvider(error=ProviderTimeout("idle")), memory)
    assert memory.display() == []


def test_the_logs_hold_numbers_only(chat, caplog):
    caplog.set_level(logging.DEBUG)
    ask(chat, FakeLLMProvider([SEEN]))
    assert "image_answer" in caplog.text
    for secret in (data_url()[:40], base64.b64encode(JPEG).decode("ascii")[:12], QUESTION, SEEN):
        assert secret not in caplog.text


# --- the model of the images --------------------------------------------------------------------------


@pytest.fixture
def together(monkeypatch):
    for variable in ("LLM_MODEL_IMAGE", "LLM_MAX_TOKENS_IMAGE", "LLM_FALLBACK_MODEL"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "together")
    monkeypatch.setenv("TOGETHER_API_KEY", "test-key-not-real")
    return monkeypatch


def test_the_image_role_has_its_model_and_its_limit_with_both_providers(together):
    assert config.model_for("image", "together") == config.TOGETHER_IMAGE_MODEL
    assert config.model_for("image", "groq") == config.GROQ_DEFAULT_MODEL   # the one of the first chat, which reads images
    assert config.max_tokens_for("image", "together") == 2048
    assert config.max_tokens_for("image", "groq") == 1024
    together.setenv("LLM_MAX_TOKENS_IMAGE", "600")
    assert config.max_tokens_for("image") == 600


def test_an_image_never_goes_to_the_fallback_model(together):
    """The fallback model of the team may only read text: it would answer without seeing the image."""
    together.setenv("LLM_FALLBACK_MODEL", "some/text-only-model")
    assert factory.build_llm("image").fallback_model == ""
    assert factory.build_llm("chat").fallback_model == "some/text-only-model"


def test_the_image_model_is_built_like_the_one_of_the_chat(chat, together):
    llm = chat.build_image_llm()
    assert (llm.role, llm.model, llm.max_retries) == ("image", config.TOGETHER_IMAGE_MODEL, 2)
    answer = FakeLLMProvider([SEEN])
    answer.params = llm.params
    ask(chat, answer)
    assert answer.calls[0]["params"].max_tokens == 2048   # the limit of the role, not a constant
