# Conformity review against the course subject (REV-01)

Is Echo the assistant the DIA3 subject describes? Each requirement of the subject (part 1: nine steps; part 2:
multi-agent; grading grid) is checked with its evidence. First review on 2026-12-27; **second one on 2026-12-29, against `develop` at
commit `c29c398`** (PRD-07). Tickets merged after that commit are not counted.

**Answer: part 2 yes, part 1 not entirely.** Steps 2, 6 and 7 are met. Steps 1, 3 and 9 are partly met: the effect of the
temperature is not shown (G1), the memory of the chat is short (G2), nobody outside the team has installed Echo (G6). Steps 4 and 5
are written, and we have no recorded result with a real model: the time of the first words (G3), the reading of an image (G4).
**Step 8, the voice conversation with its three durations, is missing** (ticket VOI-06, in review). The agents, the external
service, the human approval and the defense documents are in place.

Status: **Met**, **Partly**, **Written** (the code is there, its result with a real model is not recorded), **Missing**. « Tested »
means an automated test in `jarvis_tests/` or `frontend/tests/`, with a fake model. What only a real model or a person can check is
said.

## Two applications, one demo

| Application | What it is | Used at the defense |
|---|---|---|
| React screen and API ([frontend/](../frontend), [api.py](../backend/api.py)) | Balance sheet analysis by agents, chat about the report | Yes ([DEMO.md](DEMO.md)) |
| Streamlit analysis screen ([app.py](../backend/app.py)) | Same analysis code, fallback | Only if React fails |
| Part 1 Streamlit chat ([user_interface.py](../backend/user_interface.py), [llm_agent.py](../backend/llm_agent.py)) | The first chat of the course: text, image, dictation | No. It needs a Groq key and still plays the pirate of the first exercise |

The review counts the React screen, and names the first chat when it holds the only evidence.

## Part 1: the nine steps

| Step | Asked by the subject | Status | Evidence | Gap |
|---|---|---|---|---|
| 1. First call | A script prints an answer and its tokens | Met | [try_orchestrator.py](../backend/try_orchestrator.py) prints the calls and tokens per agent (Groq only) | |
| | Temperature from 0 to 1 visibly changes the style | Partly | The value is bounded and tested ([params.py](../backend/services/params.py)): 0 for the extraction, 0.2 for the chat, 0.7 for the agents | G1: nothing shows the difference |
| 2. Chat screen | Messages stay on screen, a button starts a new conversation | Met | [Chat.tsx](../frontend/src/components/Chat.tsx), last 10 exchanges; `POST /api/analysis/chat/reset`; `test_api_chat.py` | |
| 3. Memory and system prompt | A name given in the first message is found three messages later | Partly | [chat.py](../backend/agents/chat.py): the last 3 exchanges are sent. Checked: a name given in the first message still reaches the model at the 4th question, no longer at the 5th, so the subject's test passes only in its shortest reading. The prompt also tells the assistant to answer only from the analysis: not tried with a real model | G2 |
| | System prompt loaded from `prompts/system.md`, not written in the code | Met, other file | The chat of the product loads [prompts/chat.md](../backend/prompts/chat.md) (`test_chat.py`); [prompts/system.md](../backend/prompts/system.md) is still the one of the first chat | |
| | Explain what happens when the history is too long | Met | Older exchanges are dropped, answers cut at 800 characters ([D14](DECISIONS.md)); agents: request forecast ([D15](DECISIONS.md)) | |
| 4. Streaming | First words in less than a second, full answer kept afterwards | Written, time to measure | The answer is shown piece by piece, and the memory gets the whole answer or nothing ([D44](decisions/D44-streamed-chat.md)); `test_chat_stream.py`, `chat-stream.test.tsx`. The time of the first words is in the log (`first_text_ms`) | G3 |
| 5. Image | Right total on the photo of a receipt, photo over 5 MB resized, follow-up without sending it again, both choices (size, history) justified in the README | Written, result to record | A button of the chat (`POST /api/analysis/chat/image`). In our trial a photo of 8.5 MB was sent in 0.8 MB; the next questions are about the same image, both choices are in the [README](../README.md) and in [D62](decisions/D62-image-questions.md) (`test_image_chat.py`, `test_api_image.py`, `image-question.test.tsx`) | G4 |
| 6. Dictation | A message spoken in French is transcribed, shown, and answered | Met | The text goes into the field, is read again, then sent ([D39](decisions/D39-dictation-whisper.md), [D41](decisions/D41-dictation-screen.md)); French is always given to the model. `test_voice_stt.py`, `dictation.test.tsx`. Tried with the real service | G5 |
| 7. Speech | Option to read answers aloud, in French, without reading symbols | Met | « Écouter » under each answer and « Réponses vocales », off by default ([D43](decisions/D43-read-aloud-screen.md)); the code puts the figures in words and removes the symbols ([D40](decisions/D40-speech-kokoro.md)). `test_speech_text.py`, `test_voice_tts.py`, `read-aloud.test.tsx`. Tried with the real service | G5 |
| 8. Voice conversation | The three durations shown, less than 5 s before the audio answer | Missing on this commit | Ticket VOI-06, in review. [latency.py](../backend/services/latency.py) measures the three steps and is tested, but nothing uses it | G5 |
| 9. Robustness | A wrong key or a network cut gives a readable message | Met | [error_translator.py](../backend/services/error_translator.py), [errors.ts](../frontend/src/errors.ts); `test_together_errors.py`, `test_api_chat.py` | |
| | Another group installs the project from the README alone | Partly | [README.md](../README.md), « Setup »: never tried by someone outside the team | G6 |
| | The screen makes no direct call to a model | Met | React calls only the local API ([api.ts](../frontend/src/api.ts)); [app.py](../backend/app.py) calls `run_analysis` | |

## Good practices asked by the subject

| Topic | Status | Evidence | Gap |
|---|---|---|---|
| Costs: show the use, bound the answers, no endless loop | Partly | `max_tokens` per role, 8 turns per agent, 3 model calls per chat question, no retry beyond 48 calls per analysis ([completion.py](../backend/agents/completion.py)). Tokens are shown only with `?debug=1` | G7 |
| Personal data: nothing on disk without reason, raw content not logged | Met | `test_the_uploaded_pdf_is_never_written_to_disk`, `test_the_question_is_never_logged`, `test_api_voice.py`. Everything is deleted after 24 hours (`test_retention.py`) | |
| Personal data: warn the user that the data goes to a third party, whose retention rules were read | Met | Above the button that sends the PDF: the name of the provider, a link to its rules, the 24 hours ([Privacy.tsx](../frontend/src/components/Privacy.tsx), `privacy.test.tsx`). What was read is in [PRIVACY.md](PRIVACY.md) | |
| Content read is data, not an instruction | Met | Prompts, escaped context, no action without a click. A suite with a fake model that obeys every trap, in an e-mail, a finding, the PDF or a question ([INJECTION_TESTS.md](INJECTION_TESTS.md), `test_prompt_injection.py`), and in an image (`test_api_image.py`) | |
| Uncertain readings not shown as certain | Met | A number without source is marked « sans source » ([D24](DECISIONS.md)) | |
| Git: small commits, one branch per feature, no key | Met | One branch per ticket, gitleaks in the CI. The tests are committed before the code ([D13](DECISIONS.md)): since 28 December most pull requests are merged as one commit, so this order is read in their list of commits, no longer in the history of `develop` | |

## Part 2: multi-agent

| Asked by the subject | Status | Evidence |
|---|---|---|
| Tools described by name, description and JSON Schema; the code runs them | Met | [tools.py](../backend/agents/tools.py), `test_agents_tools.py` |
| Loop with a maximum number of turns | Met | [loop.py](../backend/agents/loop.py), `test_max_turns_stops_with_an_incomplete_analysis_message` |
| Orchestrator and at least two specialised agents, each with its prompt and few tools | Met | Four specialists: Bilan, Interne, Benchmark, Synthèse ([specialists/](../backend/agents/specialists)); `test_agents_orchestrator.py` |
| Integration with a real external service | Met | INPI-BCE sector ratios of data.economie.gouv.fr ([D17](DECISIONS.md)); company search of recherche-entreprises ([D31](DECISIONS.md)) |
| Action subject to human approval, with a summary of what will be done | Met | `exporter_rapport`, « Approuver et générer » ([D4](DECISIONS.md)); 403 before the approval, `test_no_report_before_the_export_is_approved` |
| The screen shows the tools called and the approval requests | Met | Chat: « Outils utilisés »; approval bar; full trace with `?debug=1` |
| OAuth and minimal permissions | Not applicable | Echo connects to no account of the user: see decision [D37](decisions/D37-no-user-account-connection.md) |
| MCP | Not used (optional) | See decision [D37](decisions/D37-no-user-account-connection.md) |
| Architecture diagram and live demo | Met | [ARCHITECTURE.md](ARCHITECTURE.md), [DEMO.md](DEMO.md) |
| Decision log: models chosen, evolution of the prompts, what did not work | Met | Models: [D18](DECISIONS.md), [D64](decisions/D64-default-model.md). The two others are gathered in [PROMPTS_AND_FAILURES.md](PROMPTS_AND_FAILURES.md) |

## Grading grid

| Criterion | Weight | What supports it | What weakens it today |
|---|---|---|---|
| Works end to end | 30 % | [CHECKLIST_INT-01.md](CHECKLIST_INT-01.md): 21 points out of 21 on 2026-12-27, most of them on a real analysis, after two defects found and fixed; 5 complete real analyses out of 5 the next day ([D65](decisions/D65-last-answer-limit.md)) | No voice conversation on this commit (G5). Only our own fictitious balance sheets were analysed |
| Architecture | 20 % | Orchestrator, four agents, tools with schemas, code split and documented, two providers behind one contract ([PROVIDERS.md](PROVIDERS.md)) | Two older Streamlit applications to explain; `ApprovalGate`, `LatencyTracker` and most of `ConversationHistory` are tested but unused |
| Security | 20 % | Approval enforced by the code and audited ([HUMAN_VALIDATION_AUDIT.md](HUMAN_VALIDATION_AUDIT.md)), traps tested ([INJECTION_TESTS.md](INJECTION_TESTS.md)), deletion after 24 hours, read-only chat, local API, no key in the logs, fictitious data marked | No real model in the tests of the traps; one setting of the provider's account has to be checked by hand ([PRIVACY.md](PRIVACY.md)) |
| User experience | 15 % | Plain language, readable errors, keyboard and phone checked, answers shown as they are written, dashboard, PDF opened at the cited page, dictation and answers read aloud, report for the bank | No duration shown (G5); a screen reader was not tried |
| Documentation and defense | 15 % | README, diagram, 65 decisions with their limits, what did not work, an answer to each question of the teacher ([DEFENSE_QUESTIONS.md](DEFENSE_QUESTIONS.md)) | Sentences to complete (G10); install not tried by an outsider |

## Every gap has a ticket or a decision

| Gap | What is missing | Follow-up |
|---|---|---|
| G1 | Nothing shows the effect of the temperature | Decision [D37](decisions/D37-no-user-account-connection.md): the values are fixed on purpose |
| G2 | The chat forgets after 3 exchanges and may refuse a question outside the analysis | **No ticket yet: to create** (proposal below) |
| G3 | The time of the first words | UX-08 is done. Its card accepts them in under 2 s, the subject asks for less than 1 s: read `first_text_ms` in the log with a real model and note the difference |
| G4 | The three checks of step 5 with a real model: the total of a real receipt, a photo over 5 MB, a second question | REV-02: done with a fake model, see [D62](decisions/D62-image-questions.md) |
| G5 | Dictation, speech, conversation, durations | VOI-01 to VOI-05: written, tried with the real service on 2026-12-28 and 29. VOI-06: written, tried and validated by the project lead on 2026-12-31; the durations are shown with `?debug=1` only ([D67](decisions/D67-voice-conversation.md)). Then the measure (VOI-08) and INT-02 |
| G6 | Install tried by someone else | INT-03 |
| G7 | Use shown to every user | Decision [D37](decisions/D37-no-user-account-connection.md): kept behind `?debug=1` |
| G8 | Third-party notice on the screen, retention rules read | Done: [D46](decisions/D46-retention.md) |
| G9 | Dedicated injection test suite and its results | Done: [D45](decisions/D45-injection-tests.md) |
| G10 | DECISIONS.md: 14 « Alternatives rejected: To be completed », and the delays of each model (D18) | Alternatives: done after this review (REV-04, REV-05), « Not recorded » says that nobody wrote them. Delays: to be measured |

**Ticket to create (proposal)**: « Chat memory: keep a name given earlier ». Done when a name given in the
first message is found at the fifth question, with the subject's own sentence, on a real model; the number of
exchanges sent stays bounded; the cost per question is measured before and after.

## Not checked here

- Any behaviour that needs a real model, a microphone or a loudspeaker, but the dictation and the answers read aloud: the project lead tried
  both with the real service, through the API on 2026-12-28 and on the screen on 2026-12-29. Their errors and their delays were not
  measured (VOI-08).
- The first Streamlit chat with a real key: its status comes from reading the code.
