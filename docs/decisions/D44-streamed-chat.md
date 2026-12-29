# D44. Streamed chat: a preview made of events, one stored answer

Same format as [DECISIONS.md](../DECISIONS.md). Ticket UX-08, asked by the course subject (step 4).

- **Context**: the chat answered in one block. The provider already streams each call (D18), but the pieces were put
  back together on the server.
- **Choice**:
  - **the same route**, streamed when the client sends `Accept: text/event-stream` (server-sent events). Without it
    nothing changes, so the other clients keep working;
  - four events: `delta` (a piece), `restart` (forget the pieces), `done` (the stored answer, which replaces the
    preview), `error`. `restart` exists because the text that comes with a tool call is not the answer, and because a
    call that starts again (retry, fallback model) says everything again;
  - **the question runs in its own thread**, which does not depend on the connection: a client that leaves changes
    nothing, and the memory gets the whole answer or nothing. After a cut, even before the first word, the screen reads
    the conversation again until the question is finished; it never sends it twice. A page loaded again does the same;
  - the proxy of Vite closes the connection of the browser when the API stops. By default it kept it open, and the
    screen waited for ever;
  - a failure before the first event keeps its HTTP status;
  - the reasoning of the model (`<think>` included) is filtered piece by piece, as it is in the final answer;
  - on the screen, a figure is shown once what follows it has arrived: « 7 200 » could still become « 7 200 000 € »;
  - the agent loop does not know that it is streamed: a wrapper of the model
    ([chat_stream.py](../../backend/agents/chat_stream.py)) listens for the time of one question.
- **Consequence**: the time of the first word is measured for each answer (`first_text_ms` in the `done` event and in
  the log line `chat_stream`). The hands-free mode (VOI-06) can use the same events.
- **Tests (written first)**: `test_chat_stream.py` (the application is called directly, to check that a piece leaves
  before the model has finished), `tests/unit/event-reader.test.ts`, `tests/components/chat-stream.test.tsx`. Tried in
  Chrome with a fake model, also with the API killed during an answer and before its first word.
- **Limit**:
  - **the time of the first word with the real model is not measured.** The ticket asks for less than 2 seconds, the
    course subject for less than 1. A model that reasons before it writes (Qwen4 Max) sends nothing meanwhile;
  - an answer that needs a tool starts after the tool;
  - with Groq the whole text comes in one piece; the Streamlit screen does not stream.
- **Alternatives rejected**: a second route (two contracts for the same question); `EventSource` (it cannot send a
  question in the body); storing the pieces as they come (half an answer would stay in the memory after a failure).
