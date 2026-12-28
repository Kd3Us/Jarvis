# D43. Answers read aloud: off by default, one voice at a time, stopped during the click

Same format as [DECISIONS.md](../DECISIONS.md). Ticket VOI-05, on the voice contract of D29.

- **Context**: answering aloud is part of the subject of the course. A voice that starts alone, or that does not stop at
  once, is worse than no voice.
- **Choice**:
  - a « Écouter » button on each answer of the chat, and a « Réponses vocales » switch, **off by default** and kept for
    the next visit. When it is on, a new answer is read by itself; an answer already on the screen never is;
  - when it is on, the question is sent with `spoken: true` (D29), so that the model can give a shorter answer (VOI-04);
  - **an answer is read part by part** ([speechParts.ts](../../frontend/src/voice/speechParts.ts)): a first part of
    about 240 characters, so that the sound starts early, then parts of 900. The next part is asked while the previous
    one speaks. A part ends with a sentence (« 2. », « p. 2 » and « M. » are not ends) and a table stays in one part;
    only a sentence over 900 characters is cut, between two words;
  - **« Arrêter » silences the player during the click**: nothing is awaited, a sound that arrives later is dropped, and
    the player loses its source, so that the « play » key of the keyboard cannot start it again;
  - only one voice at a time. It stops when another answer is read, a question is sent, an answer arrives, a
    conversation starts, the panel is closed or the page goes away;
  - **what the voice is doing is told at the bottom of the panel, always visible**: the end of a long answer is not.
    There are the messages, a second « Arrêter », and the note that says that the sound of the stub is fictitious
    (`stub: true`), kept after the sound;
  - the failures the user can act on have their own text in French and in English (voice not installed, too many
    requests, too slow, Echo stopped, sound blocked by the browser); the others share one. The answer stays written.
- **Consequence**: works with `VOICE_STUB=1`, without a provider. The text sent is the one of the answer: cleaning it is
  the work of the server (VOI-03, another pull request).
- **Tests (written first)**: `tests/unit/speech-parts.test.ts`, `tests/components/read-aloud.test.tsx`, with a fake
  player. Tried in Chrome with the sound of the stub.
- **Limit**:
  - **no real voice was heard yet**: the time before the first sound and the pause between two parts are to be measured
    with VOI-03;
  - **Safari was not tried**: every sound starts after a network call, which it may refuse. The screen then says that
    the browser blocked the sound;
  - one part more than what was heard can be asked, and paid, when the user stops;
  - only the answers of the chat are read, not the report.
- **Alternatives rejected**: one call for the whole answer (long silence first); the voice of the browser (it depends on
  the computer, so on the one of the demo).
