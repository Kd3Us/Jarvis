"""A question about an image attached in the chat (REV-02, D62).

**The image and the analysis never meet.** The image model receives its instructions, the last questions about images
(as text), the question and the image: never the analysis, the text of the PDF, nor a tool. What it answers is only
shown. These exchanges are marked with ``IMAGE_SOURCE`` and ``ChatMemory.messages_for_model`` leaves them out: no figure
read in an image reaches the model of the chat, a finding or the report.

**Nothing of the image is kept.** It comes with every question (the screen holds it) and goes to the model: not kept in
memory, not written on the disk, not logged. It is not decoded here either: its type, its first bytes and its size are
checked, then it is passed on as it came. Making it smaller is the work of the screen (``frontend/src/image``).
"""

from __future__ import annotations

import base64
import binascii
import logging
import re
from pathlib import Path
from typing import Any

from providers.base import LLMProvider
from services.history import ConversationHistory, MessageBuilder
from services.params import GenerationParams

from agents.chat import (
    CHAT_MAX_RETRIES,
    EMPTY_ANSWER_MESSAGE,
    HISTORY_ANSWER_CHARS,
    IMAGE_SOURCE,
    MODEL_EXCHANGES,
    ChatAnswer,
    ChatMemory,
    _shorten,
    check_question,
)
from agents.loop import CUT_NOTICE, FINISH_LENGTH

log = logging.getLogger(__name__)

__all__ = [
    "IMAGE_SOURCE",
    "ImageTooHeavy",
    "answer_about_image",
    "build_image_llm",
    "check_image",
    "load_image_prompt",
]

MAX_IMAGE_CHARS = 4 * 1024 * 1024   # of the data URL, once encoded (docs/API_CONTRACT.md)
IMAGE_MAX_TOKENS = 1024             # of a model without settings of its own (tests); else config.max_tokens_for("image")
IMAGE_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "image.md"
IMAGE_NOTICE = ("Lu sur l'image par un modèle, qui peut se tromper : vérifiez les chiffres. "
                "Cette réponse ne change rien à l'analyse.")

_SIGNATURES = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG\r\n\x1a\n"}
_DATA_URL = re.compile(r"data:(image/(?:jpeg|png));base64,([A-Za-z0-9+/]++={0,2})")

NOT_AN_IMAGE_MESSAGE = "Image illisible : joignez une photo ou une capture d'écran en JPEG ou en PNG."
TOO_HEAVY_MESSAGE = "Image trop lourde : 4 Mo au plus une fois encodée. Joignez une image plus petite, en JPEG ou en PNG."


class ImageTooHeavy(ValueError):
    """The image is over the limit."""


def check_image(image: Any) -> str:
    """``image`` unchanged if it is the data URL of a JPEG or a PNG, or ValueError with a readable reason (French)."""
    if not isinstance(image, str):
        raise ValueError(NOT_AN_IMAGE_MESSAGE)  # noqa: TRY004 - contract: invalid = ValueError
    if len(image) > MAX_IMAGE_CHARS:
        raise ImageTooHeavy(TOO_HEAVY_MESSAGE)
    parts = _DATA_URL.fullmatch(image)
    if parts is None:
        raise ValueError(NOT_AN_IMAGE_MESSAGE)
    media_type, encoded = parts.groups()
    try:
        data = base64.b64decode(encoded, validate=True)
    except binascii.Error:
        raise ValueError(NOT_AN_IMAGE_MESSAGE) from None
    if not data.startswith(_SIGNATURES[media_type]):
        raise ValueError(NOT_AN_IMAGE_MESSAGE)
    return image


def load_image_prompt() -> str:
    return IMAGE_PROMPT_PATH.read_text(encoding="utf-8")


def build_image_llm() -> LLMProvider:
    """The provider of the ``image`` role, with the retries of the chat. It has no fallback model (``providers.factory``)."""
    import config
    from providers.factory import build_llm

    return build_llm(config.ROLE_IMAGE, max_retries=CHAT_MAX_RETRIES)


def _params(llm: LLMProvider) -> GenerationParams:
    """The ``max_tokens`` of the role, and no freedom in the words: figures are copied."""
    params = getattr(llm, "params", None)
    max_tokens = params.max_tokens if isinstance(params, GenerationParams) else IMAGE_MAX_TOKENS
    return GenerationParams.from_request({"max_tokens": max_tokens, "temperature": 0})


def _history(memory: ChatMemory) -> list[dict]:
    """The last questions about images. Their image is replaced by a text: only the last one is sent."""
    messages: list[dict] = []
    for question, answer in memory.about_images()[-MODEL_EXCHANGES:]:
        answer = answer.removesuffix(f"\n\n{IMAGE_NOTICE}")   # added by the code: the model would write it too
        messages.append({"role": "user", "content": f"{ConversationHistory.IMAGE_PLACEHOLDER} {question}"})
        messages.append({"role": "assistant", "content": _shorten(answer, HISTORY_ANSWER_CHARS)})
    return messages


def answer_about_image(question: str, image: str, llm: LLMProvider, memory: ChatMemory) -> ChatAnswer:
    """Answer one question about ``image``. Raises what the provider raises (nothing stored then)."""
    question, image = check_question(question), check_image(image)
    response = llm.complete([
        {"role": "system", "content": load_image_prompt()},
        *_history(memory),
        MessageBuilder.build_message("user", question, image),
    ], params=_params(llm))

    text = response.text.strip()
    if text:
        cut = CUT_NOTICE if response.finish_reason == FINISH_LENGTH else ""
        text = f"{text}{cut}\n\n{IMAGE_NOTICE}"
    else:
        text = EMPTY_ANSWER_MESSAGE
    tokens = response.usage.total_tokens
    memory.add(question, text, [IMAGE_SOURCE])
    log.info("image_answer question_chars=%d answer_chars=%d image_chars=%d tokens=%d finish=%s",
             len(question), len(text), len(image), tokens, response.finish_reason or "-")
    return ChatAnswer(text, [IMAGE_SOURCE], 1, tokens)
