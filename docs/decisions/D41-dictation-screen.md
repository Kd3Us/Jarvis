# D41. Dictation on the screen: the text is shown before it can be sent, the microphone goes off at the click

Same format as [DECISIONS.md](../DECISIONS.md). Ticket VOI-02, on the voice contract of D29.

- **Context**: asking by voice is part of the subject of the course. A dictated question can hold a wrong figure or a
  wrong name.
- **Choice**:
  - a microphone button in the field of the chat. The text **joins the draft, stays editable and is never sent
    alone**; the screen asks to read it, above all the figures and the names, and the field grows to show it whole;
  - **the text stays 0.7 s on the screen before the chat can send it**: an Enter key held down, or a second click on the
    stop button, would otherwise send it unread or turn the microphone on again. The 0.7 s is a choice, to be adjusted;
  - the recorder of the browser (`MediaRecorder`), no dependency: WebM, or MP4 for a Safari older than 18.4, two formats
    of the contract. The recording is sent as it is, in memory;
  - it stops by itself at 59 seconds, just under the limit of the route;
  - **the microphone is released at the click on stop or on « Annuler »**, when the time is over, when the panel is
    closed, when an analysis starts and when the page goes away. In the last three cases what was said is dropped;
  - each failure (microphone refused, absent or already used, browser without recorder, silence, service not available
    or too busy) has its own text in French and in English. After a failure, the typed chat still works;
  - the answer of the stub is announced as fictitious (`stub: true`).
- **Consequence**: works with `VOICE_STUB=1`, without a provider. A question cannot be sent during a dictation, not even
  while the browser asks for the microphone: « Annuler » gives the field back. The state is in
  [useDictation.ts](../../frontend/src/voice/useDictation.ts). The live conversation (VOI-06) keeps the microphone open, so it has its own
  ([D67](D67-voice-conversation.md)).
- **Tests (written first)**: `tests/unit/recording.test.ts`, `tests/components/dictation.test.tsx`, with a fake
  microphone. Tried in Chrome with its simulated microphone and the stub.
- **Limit**:
  - tried with a real voice on 2026-12-29: the quality of the text depends on the microphone and on the model (VOI-01);
  - Safari, Firefox and a screen reader: to validate by a person;
  - the browser only gives the microphone to a page opened on this computer or in https;
  - French only, also on the English screen: the button says so.
- **Alternatives rejected**: sending the question as soon as it is transcribed (a wrong figure would leave with it);
  the speech recognition of the browser (absent from some browsers, and others send the sound to a service we do not
  choose: [MDN](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition), read on 2026-12-28).
