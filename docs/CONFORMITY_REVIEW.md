# Conformity review against the course subject (REV-01)

Is Echo the assistant the DIA3 subject describes? Each requirement of the subject (part 1: nine steps; part 2:
multi-agent; grading grid) is checked against `develop` at commit `7d17806` (2026-12-27), with its evidence.
Tickets merged after that commit are not counted.

**Since then (REV-02, 2026-12-28)**: the image step is written, step 5 and gap G4 below say what is left to check.

**Answer: part 2 yes, part 1 not yet.** The agents, the external service, the human approval and the defense
documents are in place. In the application shown at the defense (React screen), the text chat works, without
streaming and with a short memory (G2, G3); **voice, image and the display of the durations are missing**. Voice
and streaming have their tickets; the image needs a decision (REV-02).

Status: **Met**, **Partly**, **Missing**. « Tested » means an automated test in `jarvis_tests/` or
`frontend/tests/`, with a fake model. What only a real model or a person can check is said.

## Two applications, one demo

| Application | What it is | Used at the defense |
|---|---|---|
| React screen and API ([frontend/](../frontend), [api.py](../backend/api.py)) | Balance sheet analysis by agents, chat about the report | Yes ([DEMO.md](DEMO.md)) |
| Streamlit analysis screen ([app.py](../backend/app.py)) | Same analysis code, fallback | Only if React fails |
| Part 1 Streamlit chat ([user_interface.py](../backend/user_interface.py), [llm_agent.py](../backend/llm_agent.py)) | The first chat of the course: text, image, dictation | No. It needs a Groq key and still plays the pirate of the first exercise |

The first chat covers some steps that the React screen does not. The review counts the React screen, and
names the first chat when it holds the only evidence.

## Part 1: the nine steps

| Step | Asked by the subject | Status | Evidence | Gap |
|---|---|---|---|---|
| 1. First call | A script prints an answer and its tokens | Met | [try_orchestrator.py](../backend/try_orchestrator.py) prints the calls and tokens per agent (Groq only) | |
| | Temperature from 0 to 1 visibly changes the style | Partly | The value is bounded and tested ([params.py](../backend/services/params.py)): 0 for the extraction, 0.2 for the chat, 0.7 for the agents | G1: nothing shows the difference |
| 2. Chat screen | Messages stay on screen, a button starts a new conversation | Met | [Chat.tsx](../frontend/src/components/Chat.tsx), last 10 exchanges; `POST /api/analysis/chat/reset`; `test_api_chat.py` | |
| 3. Memory and system prompt | A name given in the first message is found three messages later | Partly | [chat.py](../backend/agents/chat.py): the last 3 exchanges are sent. Checked: a name given in the first message still reaches the model at the 4th question, no longer at the 5th, so the subject's test passes only in its shortest reading. The prompt also tells the assistant to answer only from the analysis: not tried with a real model | G2 |
| | System prompt loaded from `prompts/system.md`, not written in the code | Met, other file | The chat of the product loads [prompts/chat.md](../backend/prompts/chat.md) (`test_chat.py`); [prompts/system.md](../backend/prompts/system.md) is still the one of the first chat | |
| | Explain what happens when the history is too long | Met | Older exchanges are dropped, answers cut at 800 characters ([D14](DECISIONS.md)); agents: request forecast ([D15](DECISIONS.md)) | |
| 4. Streaming | First words in less than a second, full answer kept afterwards | Missing | The model is called as a stream ([together_provider.py](../backend/providers/together_provider.py)), but the answer reaches the screen in one block ([D14](DECISIONS.md)) | G3 |
| 5. Image | Right total on the photo of a receipt, photo over 5 MB resized, follow-up without sending it again, both choices (size, history) justified in the README | Written, to try with a real model | A button of the chat (`POST /api/analysis/chat/image`). In our trial a photo of 8.5 MB was sent in 0.8 MB; the next questions are about the same image, both choices are in the [README](../README.md) and in [D62](decisions/D62-image-questions.md) (`test_image_chat.py`, `test_api_image.py`, `image-question.test.tsx`) | G4 |
| 6. Dictation | A message spoken in French is transcribed, shown, and answered | Missing | `POST /api/voice/transcribe` answers 501 without the stub ([D29](DECISIONS.md)). The first chat transcribes, without giving the language | G5 |
| 7. Speech | Option to read answers aloud, in French, without reading symbols | Missing | `POST /api/voice/speak` answers 501 without the stub ([D29](DECISIONS.md)) | G5 |
| 8. Voice conversation | The three durations shown, less than 5 s before the audio answer | Missing | [latency.py](../backend/services/latency.py) measures the three steps and is tested, but nothing uses it | G5 |
| 9. Robustness | A wrong key or a network cut gives a readable message | Met | [error_translator.py](../backend/services/error_translator.py), [errors.ts](../frontend/src/errors.ts); `test_together_errors.py`, `test_api_chat.py` | |
| | Another group installs the project from the README alone | Partly | [README.md](../README.md), « Setup »: never tried by someone outside the team | G6 |
| | The screen makes no direct call to a model | Met | React calls only the local API ([api.ts](../frontend/src/api.ts)); [app.py](../backend/app.py) calls `run_analysis` | |

## Good practices asked by the subject

| Topic | Status | Evidence | Gap |
|---|---|---|---|
| Costs: show the use, bound the answers, no endless loop | Partly | `max_tokens` per role, 8 turns per agent, 3 model calls per chat question, no retry beyond 48 calls per analysis ([completion.py](../backend/agents/completion.py)). Tokens are shown only with `?debug=1` | G7 |
| Personal data: nothing on disk without reason, raw content not logged | Met | `test_the_uploaded_pdf_is_never_written_to_disk`, `test_the_question_is_never_logged`, `test_api_voice.py` | |
| Personal data: warn the user that the data goes to a third party, whose retention rules were read | Missing | Said in the README and in the demo script, not on the upload screen | G8 |
| Content read is data, not an instruction | Met for text | Prompts, escaped context, no action without a click; one poisoned e-mail in the demo data. Tests exist here and there (`test_chat.py`, `test_balance_extraction.py`), without a dedicated suite nor a results note | G9 |
| Uncertain readings not shown as certain | Met | A number without source is marked « sans source » ([D24](DECISIONS.md)) | |
| Git: small commits, one branch per feature, no key | Met | One branch per ticket, tests committed before the code ([D13](DECISIONS.md)), gitleaks in the CI | |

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
| Decision log: models chosen, evolution of the prompts, what did not work | Partly | Models: [D18](DECISIONS.md). The changes of the prompts (D19, D22, D33, D35) and what failed (D9, D15, D36) are written, but scattered: see G10 |

## Grading grid

| Criterion | Weight | What supports it | What weakens it today |
|---|---|---|---|
| Works end to end | 30 % | [CHECKLIST_INT-01.md](CHECKLIST_INT-01.md): 21 points out of 21 on two real analyses | Voice and image absent. The end-to-end check of INT-01 ran on the demo PDF only, with DeepSeek and not with the default model |
| Architecture | 20 % | Orchestrator, four agents, tools with schemas, code split and documented | Two older Streamlit applications to explain; `ApprovalGate`, `ConversationHistory`, `LatencyTracker` are tested but unused |
| Security | 20 % | Approval enforced by the code, read-only chat, local API, no key in the logs, fictitious data marked | No dedicated injection test suite (QUA-04), no audit note (QUA-06), no deletion after 24 h (QUA-05) |
| User experience | 15 % | Plain language, readable errors, keyboard and phone checked | No streaming, no voice, no duration shown |
| Documentation and defense | 15 % | README, diagram, 36 decisions with their limits | Sentences to complete or outdated (G10); install not tried by an outsider |

## Every gap has a ticket or a decision

| Gap | What is missing | Follow-up |
|---|---|---|
| G1 | Nothing shows the effect of the temperature | Decision [D37](decisions/D37-no-user-account-connection.md): the values are fixed on purpose |
| G2 | The chat forgets after 3 exchanges and may refuse a question outside the analysis | **No ticket yet: to create** (proposal below) |
| G3 | Streaming | UX-08. Its card accepts the first words in under 2 s, the subject asks for less than 1 s: measure it with a real model and note the difference |
| G4 | The three checks of step 5 with a real model: the total of a real receipt, a photo over 5 MB, a second question | REV-02: done with a fake model, see [D62](decisions/D62-image-questions.md) |
| G5 | Dictation, speech, conversation, durations | VOI-01 to VOI-05: written, tried with the real service on 2026-12-28 and 29. VOI-06, with the durations: written, to try with a real voice ([D67](decisions/D67-voice-conversation.md)). Then the measure (VOI-08) and INT-02 |
| G6 | Install tried by someone else | INT-03 |
| G7 | Use shown to every user | Decision [D37](decisions/D37-no-user-account-connection.md): kept behind `?debug=1` |
| G8 | Third-party notice on the screen, retention rules read | QUA-05 |
| G9 | Dedicated injection test suite and its results | QUA-04 |
| G10 | DECISIONS.md: one summary of how the prompts changed and one of what did not work, as the subject asks; 16 « To be completed ». Outdated: README « no automated test » for the components and « Licence: to be confirmed »; ARCHITECTURE §5.1 « none (the frontend has no automated test) » and §6 « no fallback if the source is unavailable » (superseded by D27 and D32) | INT-03, whose card should name these points |

**Ticket to create (proposal)**: « Chat memory: keep a name given earlier ». Done when a name given in the
first message is found at the fifth question, with the subject's own sentence, on a real model; the number of
exchanges sent stays bounded; the cost per question is measured before and after.

## Not checked here

- Any behaviour that needs a real model, a microphone or a loudspeaker.
- The first Streamlit chat with a real key: its status comes from reading the code.
