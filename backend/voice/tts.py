"""Speech (VOI-03): French sentences read by the model of the ``voix`` role, on Together, with a fallback order.

``POST /v1/audio/speech`` (JSON), as documented on https://docs.together.ai/reference/audio-speech: ``model``,
``voice``, ``input``, ``language`` (English when it is absent, so always sent) and ``response_format=wav``.

The text is cleaned first (``voice.speech_text``), then cut into groups of short sentences, a few calls at the
same time, and the sounds are joined in order: one missing group is a failure, never a speech with a hole. The
sound stays in memory.

``FallbackSpeaker`` tries its providers in order. One that has just failed is tried last for ``PAUSE_S``, so that
each sentence does not wait for the same time limit again. Both are on the same account: the next one is not tried
when the account itself is refused (``ACCOUNT_STATUSES``).
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable, Sequence
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from typing import Protocol

from config import (
    PROVIDER_TOGETHER,
    REPO_ROOT,
    ROLE_SPEECH,
    model_for,
    tts_fallback,
    tts_voice,
)
from providers.errors import ProviderError, ProviderHTTPError

from voice.contract import LANGUAGE, Speech, Timing
from voice.speech_text import spoken_sentences
from voice.together_http import TogetherAudio
from voice.wav import Sound, build_wav, read_wav

log = logging.getLogger(__name__)

SPEECH_URL = "https://api.together.ai/v1/audio/speech"
GROUP_CHARS = 300                      # about 20 seconds of speech
PARALLEL_CALLS = 4
MAX_SOUND_BYTES = 16 * 1024 * 1024     # one group: far above what 20 seconds need
PAUSE_S = 60.0
ACCOUNT_STATUSES = frozenset({401, 402, 429})   # refused key, no credit left, too many requests


class Speaker(Protocol):
    """The ``speak`` half of ``VoiceProvider``, with what the fallback order needs."""

    name: str

    def health(self) -> bool: ...

    def speak(self, text: str, voice: str, format: str) -> Speech: ...


def has_words(text: str) -> bool:
    """False for a text made of symbols only: there is nothing to say."""
    return bool(spoken_sentences(text))


def groups_of(sentences: Sequence[str]) -> list[list[str]]:
    """Consecutive sentences said in one call, ``GROUP_CHARS`` at most; a longer sentence is alone."""
    groups: list[list[str]] = []
    size = 0
    for sentence in sentences:
        if groups and size + 1 + len(sentence) <= GROUP_CHARS:
            groups[-1].append(sentence)
            size += 1 + len(sentence)
        else:
            groups.append([sentence])
            size = len(sentence)
    return groups


def _timings(groups: list[list[str]], sounds: list[Sound]) -> tuple[Timing, ...]:
    """Exact at the limits of each group; inside it, shared in proportion to the length of the sentences."""
    timings, before = [], 0
    for group, sound in zip(groups, sounds, strict=True):
        total, done = sum(len(sentence) for sentence in group), 0
        for sentence in group:
            limits = []
            for characters in (done, done + len(sentence)):
                limits.append(round((before + sound.samples * characters / total) * 1000 / sound.rate))
            done += len(sentence)
            timings.append(Timing(text=sentence, start_ms=limits[0], end_ms=limits[1]))
        before += sound.samples
    return tuple(timings)


class TogetherSpeaker:
    """One model and its voice: a voice belongs to a model, so the one of the request is not read here."""

    def __init__(self, client: TogetherAudio, model: str, voice: str) -> None:
        self._client = client
        self.model = model
        self.voice = voice
        self.name = f"{model}:{voice}"

    def health(self) -> bool:
        """Built with an account, so it can be called. No test call: it would be paid."""
        return True

    def speak(self, text: str, voice: str, format: str) -> Speech:
        groups = groups_of(spoken_sentences(text))
        if not groups:
            raise ValueError("rien à dire")
        sounds = self._sounds([" ".join(group) for group in groups])
        rate = sounds[0].rate
        if any(sound.rate != rate for sound in sounds):
            raise ProviderError("cadences audio différentes")
        frames = b"".join(sound.frames for sound in sounds)
        return Speech(audio=build_wav(rate, frames), format=format, voice=self.voice,
                      duration_ms=round(sum(sound.samples for sound in sounds) * 1000 / rate),
                      timings=_timings(groups, sounds))

    def _sounds(self, texts: list[str]) -> list[Sound]:
        if len(texts) == 1:
            return [self._sound(texts[0])]
        pool = ThreadPoolExecutor(max_workers=PARALLEL_CALLS, thread_name_prefix="echo-voice")
        try:
            calls = [pool.submit(self._sound, text) for text in texts]
            for call in wait(calls, return_when=FIRST_EXCEPTION).done:
                call.result()   # raises the first failure at once, whatever its place in the text
            return [call.result() for call in calls]
        finally:
            pool.shutdown(wait=False, cancel_futures=True)   # after a failure, the waiting groups are not called

    def _sound(self, text: str) -> Sound:
        body = {"model": self.model, "voice": self.voice, "input": text, "language": LANGUAGE,
                "response_format": "wav", "stream": False}
        return read_wav(self._client.post(SPEECH_URL, json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                          "application/json", "audio/wav", MAX_SOUND_BYTES))


class FallbackSpeaker:
    """The providers in order of preference. Raises the error of the first one when all fail."""

    name = "ordre de repli"

    def __init__(self, speakers: Sequence[Speaker], paused_until: dict[str, float] | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        if not speakers:
            raise ValueError("aucun fournisseur de voix")
        self._speakers = list(speakers)
        self._paused_until = {} if paused_until is None else paused_until
        self._clock = clock

    def _is_healthy(self, speaker: Speaker) -> bool:
        return speaker.health() and self._clock() >= self._paused_until.get(speaker.name, 0.0)

    def health(self) -> bool:
        return any(self._is_healthy(speaker) for speaker in self._speakers)

    def speak(self, text: str, voice: str, format: str) -> Speech:
        errors: dict[str, ProviderError] = {}
        for speaker in sorted(self._speakers, key=self._is_healthy, reverse=True):   # stable: order kept
            try:
                speech = speaker.speak(text, voice, format)
            except ProviderError as exc:
                log.warning("voice_provider_failed provider=%s error=%s", speaker.name, type(exc).__name__)
                if isinstance(exc, ProviderHTTPError) and exc.status in ACCOUNT_STATUSES:
                    raise
                errors[speaker.name] = exc
                self._paused_until[speaker.name] = self._clock() + PAUSE_S
            else:
                self._paused_until.pop(speaker.name, None)
                return speech
        raise errors[self._speakers[0].name]


# The providers that failed are remembered from one request to the next: the factory builds new objects
_PAUSED_UNTIL: dict[str, float] = {}


def build_speaker() -> FallbackSpeaker:
    """The speech of the application, from the .env (read at each call, never over the environment).

    Always Together, even when ``LLM_PROVIDER`` is ``groq``: the voice models are there.
    """
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
    client = TogetherAudio(os.getenv("TOGETHER_API_KEY"))
    speakers = [TogetherSpeaker(client, model_for(ROLE_SPEECH, PROVIDER_TOGETHER), tts_voice())]
    if fallback := tts_fallback():
        speakers.append(TogetherSpeaker(client, *fallback))
    return FallbackSpeaker(speakers, _PAUSED_UNTIL)
