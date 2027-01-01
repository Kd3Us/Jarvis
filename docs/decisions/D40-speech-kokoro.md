# D40. Speech: Kokoro on Together, text rewritten by the code before it is read, optional fallback model

Same format as [DECISIONS.md](../DECISIONS.md). Ticket VOI-03, on the contract of D29 and the model of D18.

- **Context**: `POST /api/voice/speak` only had a stub. An answer of Echo is Markdown with amounts, percentages,
  tables and formulas. Read as it is, a voice says « astérisque » or spells « 7 200 000 € » in an unknown way.
- **Choice**:
  - **the code writes what is said**: [spoken_figures.py](../../backend/voice/spoken_figures.py) and
    [french_numbers.py](../../backend/voice/french_numbers.py) put figures, amounts and dates in French words;
    [speech_text.py](../../backend/voice/speech_text.py) removes the marks, reads a table line by line (5 lines at
    most) and leaves the formulas on the screen. A list of allowed characters comes last: a symbol without a rule is
    dropped, not pronounced. No model is asked: the same text always gives the same words;
  - **a wrong figure is the worst fault of this ticket**. Every way of writing a figure that was seen, or thought of, has
    a test: minus signs of all kinds, losses in brackets, dots between thousands, « 7,2 M », « N-1 120 000 € »;
  - **[tts.py](../../backend/voice/tts.py)**, standard library, no SDK: JSON request with `language=fr` and
    `response_format=wav` ([reference](https://docs.together.ai/reference/audio-speech), read on 2026-12-28: without a
    language, English is assumed);
  - **groups of sentences** (300 characters), 4 calls at the same time, joined in order; the first failure stops them.
    The sentence timings of D29 come from the length of each sound: the service gives word timings for streamed calls
    only ([guide](https://docs.together.ai/docs/text-to-speech));
  - **the size written in the header of a sound is not trusted**, like for the dictation (D29);
  - **fallback order**: providers with `health()`, tried one after the other; one that failed is tried last for 60 s.
    The second one is a setting (`TTS_FALLBACK_MODEL`, `TTS_FALLBACK_VOICE`), **empty by default**: no other French
    voice was tried, and they cost more on the same price list. It is not called when the account is refused (key,
    credit, quota): it uses the same one;
  - **its own client** for the audio routes ([together_http.py](../../backend/voice/together_http.py)), made to be used
    by the dictation too: same transport and same errors as the text models, shorter time limits.
- **Consequence**: without a fallback, a failure gives a clear message and the text stays on the screen. Cost: $4 per
  million characters ([price list](https://docs.together.ai/docs/serverless/models), read on 2026-12-28), counted on
  the words really sent: « 7 200 000 € » is 35 characters once in words.
- **Tests (written first)**: `test_speech_text.py`, `test_voice_tts.py`, `test_voice_http.py`, on fake answers in memory.
- **Limit**:
  - listened to by the project lead with the real service, on the screen, on 2026-12-29, after a first try through the API the day
    before. **The time before the first sound and what it reads badly are not measured** (VOI-08);
  - **a figure written in a way nobody thought of can still be said wrong**: the figure of the screen is the right one.
    Two cases are ambiguous and settled by a rule: « 12.500 € » is read as twelve thousand five hundred, « Marge -
    20 % » as minus twenty (but « **Marge** - 20 % », a title and its value, as twenty);
  - an abbreviation outside the list (« DSO », « TVA ») is left to the voice; gender is right for the usual words only
    (« une facture », « un client »);
  - the sound is a WAV in base64: about 64 KB per second of speech. Enough on one computer, heavy on a network.
- **Alternatives rejected**: asking the model for a text without symbols only (nothing guarantees it; VOI-04
  asks for short spoken answers in addition); one call for the whole text (no sentence timings, longer
  wait); the streamed route (raw sound only, and the contract gives one answer).
