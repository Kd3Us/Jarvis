# D39. Dictation: Whisper on Together, French forced, duration checked after the call

Same format as [DECISIONS.md](../DECISIONS.md). Ticket VOI-01, on the contract of D29 and the model of D18.

- **Context**: `POST /api/voice/transcribe` only had a stub. The model was chosen in D18
  (`openai/whisper-large-v3`), the limits and the error codes in D29.
- **Choice**:
  - **[voice/stt.py](../../backend/voice/stt.py)**, standard library, no SDK: a `multipart/form-data` body built in
    memory, with `language=fr` and `response_format=verbose_json`, the only format that gives the duration
    ([reference](https://docs.together.ai/reference/audio-transcriptions), read on 2026-12-28);
  - **French is always sent**: the reference says a call without language is read as English. The route accepts `fr`
    only (D29), so `STT_LANGUAGE` has no effect on it;
  - **the length is checked again after the call**, from the duration the service gives: the code has no parser for
    WebM, Ogg and MP4, and a new dependency was not wanted. A WAV is measured before as well, but a compressed sound
    inside a WAV would look shorter than it is. One second of margin: a browser stopped at 60 s records a little more;
  - **the calls are in their own module** ([together_http.py](../../backend/voice/together_http.py)), for the speech
    route too (VOI-03): the transport and the errors of the chat provider, short time limits, one new attempt when the
    service is quickly unavailable, never after a quota;
  - **a voice route uses its own real provider**, on Together even with `LLM_PROVIDER=groq`, and only with the real
    models: an application built with fake ones still answers 501;
  - **an empty text is an answer**, not an error: nothing was heard, and the screen (VOI-02) has to say it.
- **Consequence**: dictation needs `TOGETHER_API_KEY`. The error messages are those of D29. Cost: $0.0015 per minute
  of audio ([price list](https://docs.together.ai/docs/serverless/models), read on 2026-12-28).
- **Tests (written first)**: `test_voice_stt.py`, `test_voice_http.py`, on fake answers in memory.
- **Limit**:
  - tried with the real service by the project lead: through the API on 2026-12-28 (« 635 900 euros » came back), then with a
    microphone on the screen on 2026-12-29. **Its errors are not measured**: the ten questions of VOI-07 are for ticket VOI-08;
  - a file that is too long is refused, but it may have been sent and paid. The size limit (10 MB) and the timer of
    the screen (VOI-02) bound it;
  - Whisper can write a sentence nobody said: about 1 % of the transcriptions in
    [a 2024 study](https://arxiv.org/abs/2402.08021), more often with long pauses. Hence the text shown before it is
    sent (VOI-02). The live conversation (VOI-06) has no such step: what it does instead is in [D67](D67-voice-conversation.md).
- **Alternatives rejected**: automatic language (a short French sentence can be read as another language); a parser
  of WebM and MP4 in the code; writing the audio to a temporary file.
