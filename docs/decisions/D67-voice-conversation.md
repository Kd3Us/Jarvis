# D67. Live conversation: a question leaves alone after a silence, and the user can speak over Echo

Same format as [DECISIONS.md](../DECISIONS.md). Ticket VOI-06, asked by the project lead on 2026-12-29, on the voice of D39 to D43 and the
streamed chat of D44.

- **Context**: with the dictation (D41) the user clicks, speaks, clicks, reads and sends. To talk with Echo while he gathers his papers, he
  must touch nothing. D39 and D41 made him read the text first, because a figure or a name can be misheard.
- **Choice**:
  - « Parler avec Echo » opens the microphone once, until « Terminer la conversation ». **Outside this mode nothing changes**: a dictated text
    goes into the field, is read again, and only leaves when the user sends it;
  - **what is said is written while it is said**: at each silence of 0.5 s, and every 2.5 s of voice in a long sentence. It leaves alone
    after 1.5 s of silence. Its last words are on the screen for less than a second before that: time to see an error, not to read it
    again. The user corrects it by speaking on, or with the next question;
  - **Echo speaks from its first complete sentence**, while the rest is being written. The next sentence is asked for while one is spoken. A
    sentence that only announces a tool (« Je vais relire le bilan. ») can be heard too: the durations are those of the real answer;
  - **a voice over Echo holds it at once**. A question then replaces the answer, which stays written; a noise lets it go on, 0.4 s before the
    place where it stopped. « Stop » or « attends » alone, like the button « Interrompre », only ask for silence: a question that waits goes
    back into the field;
  - **four things keep Echo from hearing itself**: the echo cancellation of the browser; a louder voice needed while it speaks; a sentence
    that is a piece of what it has just said, with less than one wrong word out of four, is its own (a question mark or a word like
    « pourquoi » says that it is not); after two false alarms without a question between them, it no longer listens while it speaks, and
    advises a headset;
  - **a question that comes too early waits**: what is said while the previous one is still being answered is asked next, in one piece. A
    question without an answer goes back into the field, unless another one waits;
  - sentences that Whisper is known to write on a silence (« Sous-titres réalisés par… »,
    [list](https://github.com/openai/whisper/discussions/928), read on 2026-12-29) are dropped;
  - **how long each answer took is measured for us, not for the user**: from the end of the question to the first sound, then what is before
    the question leaves, the start of the answer, the voice, and the dictation alone, which takes place during the silence. It is on the
    screen only with `?debug=1` in the address, like « Détails techniques » ([D20](../DECISIONS.md)): asked by the project lead after his trial
    of 2026-12-31. The user keeps the sentence that says how the mode works. The course subject wants the three durations on the screen after
    each exchange (step 8): the demo is opened with `?debug=1` ([DEMO.md](../DEMO.md));
  - the microphone closes with the panel, with another analysis, when an answer fails, and after two minutes without a word. One question lasts
    30 s at most: what follows is not kept, until a silence of half a second.
- **Consequence**: no change in the API and no new dependency. The rules are in [conversation.ts](../../frontend/src/voice/conversation.ts) and
  [speechDetector.ts](../../frontend/src/voice/speechDetector.ts), without React nor browser, so that the tests can write sounds and silences.
  A long question is dictated several times: by our calculation, about 25 s of sound are paid for a question of 9 s ($0.0006 at the price of
  D39) and three minutes for one of 30 s ($0.005), a little more with many pauses.
- **Tests (written first)**: `speech-detector.test.ts`, `conversation.test.ts`, `live-voice.test.ts`, `conversation.test.tsx`,
  `live-sound.test.tsx`, `debug-mode.test.tsx`. Tried in Chrome with a synthetic French voice in place of the microphone and fake models: a
  question, an interruption, the words of Echo coming back in the microphone, a long question. **Then tried and validated by the project lead,
  on 2026-12-31.**
- **Limit**:
  - **no measure is recorded from this trial**, neither the times nor the misheard words. The thresholds of loudness and all the times are still
    a first choice, to adjust by listening (VOI-08). The target of the ticket, under 5 s before the first sound, is to be measured: 1.5 s are
    the silence;
  - a figure misheard leaves with the question. The text is on the screen, but nobody has to read it. The model is told to take its figures from
    the analysis (D14): a prompt does not guarantee it;
  - in a room where people talk, their words are questions too;
  - a user who repeats the words of Echo over it can be taken for its echo, when the dictation writes no question mark;
  - the server cannot stop an answer: a question asked over Echo waits for the end of the one being written (it is no longer spoken);
  - Firefox and Safari were not tried. Safari may refuse a sound that starts without a click;
  - French only, like the dictation.
- **Alternatives rejected**: the live transcription of Together (a [WebSocket](https://docs.together.ai/docs/inference/transcription/streaming),
  read on 2026-12-29: the API would need a WebSocket client, a new dependency, and a second contract); a model that recognises a voice, in
  the browser (a new dependency too); reading the text before it leaves (it is the dictation, which stays); a key to hold while speaking (the
  hands are not free).
