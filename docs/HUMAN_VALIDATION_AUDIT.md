# Human validation: the audit

Ticket QUA-06, on 2026-12-28. Tests: [test_human_validation_audit.py](../jarvis_tests/test_human_validation_audit.py),
run with all the others.

**In short**

- Echo never writes to the balance sheet of the user. The PDF is read in memory, and the whole path (upload, analysis
  with the real tools of the agents, chat, approval, report, saved file) writes, deletes or renames **no file**.
- The report cannot be exported without a click on « Approuver et générer ».
- One gap was found, and corrected: four scripts run by hand could write their result over a PDF, when its path was
  given to them. Three now accept only a `.json` file, and `make_bilan_pdf.py` no longer replaces a file that is not its
  own. They say so before any paid call.

## Where the validation is

The card names `backend/agents/approval.py`. **That file is not the one that protects the application**: its
`ApprovalGate` is used by its tests only. The real path is:

1. the export is the only tool with `requires_confirmation=True`
   ([synthese.py](../backend/agents/specialists/synthese.py)): the loop never runs it, it writes a request;
2. the request waits, and `GET /api/analysis/report` answers `403 approval_required`;
3. a click calls `POST /api/analysis/pending/{index}/approve`, the only route that runs the action
   (`approve`, [agent.py](../backend/agents/agent.py)). Streamlit has the same button;
4. the report is built in memory and downloaded by the browser.

## What was checked

| Question | Answer | How it is proved |
|---|---|---|
| Can the path write in the balance sheet, or anywhere? | No | The whole path runs while Python reports every file written, deleted or renamed and every program started: the list is empty. The normalized balance sheet is the same before and after. The React screen is what was tested; for the Streamlit fallback, its source code was read. |
| Can the findings leave before the approval? | Only on the screen, in the project file (« Enregistrer l'analyse », UX-05) and in the older saved analysis | Every address of the API is read before the approval: only these three give the findings. |
| Can a model act without approval? | No | Every tool of every agent and of the chat is on a list of tools that only read or compute. The export is the only one that acts, and it waits. |
| Can something other than a click approve? | No | `approve` is used by the route of the button and by the button of Streamlit, and the state « approuvée » is written nowhere else. |
| Is a refusal final? | Yes | An action refused cannot be approved afterwards (`409 not_pending`). |
| Is an approval valid for the next analysis? | No | After a new analysis, or an approved one saved then loaded, the report is refused again. |
| Can the analysis change between the approval and the download? | No | The chat only reads: same findings, same report. |
| Can another web page approve in the user's place? | No | Host, Origin and `X-Echo` are checked on every POST (`test_api_security.py`). |

**The usual new ways out make a test fail.** The tests also read the source code: a new module that can write a file, a
new tool without approval, a new use of `approve`, a new address that gives the findings, a new host called during the
analysis or a new downloadable file must be added to a list, with its reason. Eleven such changes were tried on a
copy of the code, and each made a test fail. A library that writes a file by itself, under a name these tests do not
know, would still pass: the review of the pull request stays necessary.

## What leaves without an approval, on purpose

| What | Why it is accepted |
|---|---|
| The older saved analysis (`GET /api/analysis/saved-file`, no button on the React screen since UX-06): the analysis in JSON | Intended: **the approval is about the final report**, not about the copy the user keeps for himself (project lead, 2026-12-28). The user asks for it with a click, no agent can. It holds the same findings as the report. |
| « Enregistrer l'analyse », the project file (`GET /api/project/export`, UX-05): the analysis, its balance sheet and the conversation, in JSON | Intended, for the same reason (same decision). The approval does not leave with the file: once loaded again, the report waits for a new one. |
| The text of the PDF, sent to the model provider | It is the analysis itself, started by the user who drops the file. |
| An image attached to a question, sent to the model provider (REV-02) | The user attaches it and asks. The screen says that it goes to an outside service. |
| The recording of a question, or the text of an answer to read aloud, sent to Together (VOI-01, VOI-03) | The user presses the microphone or « Écouter », or turns « Réponses vocales » on. |
| The SIREN, typed or read in the PDF, sent to `recherche-entreprises.api.gouv.fr`; the NAF class, sent to `data.economie.gouv.fr` | Public services of the State, read only. They give the official activity and the figures of the sector. |
| The search model (470 MB), downloaded from Hugging Face the first time, into the cache of the computer | Installation, not data of the user. It is the one file written on this path, and the tests use a small replacement for it. |
| Printing or copying the screen | A page cannot prevent it. |
| Scripts run by hand (`try_orchestrator.py --save`, `try_balance_extraction.py --output`, `refresh_sector_ratios.py --out`, `make_bilan_pdf.py --output`) | A person types the command. The first three write only `.json` files. The last one writes the demo PDF, under a new name or over `data/bilan.pdf`, its own file. |

## Limits

- Echo does not know **who** approves: no account, whoever is at the computer can click.
- Another program on the same computer could call the local API and send the header. The API listens on 127.0.0.1
  only.
- The approval is about the export of the report, not about each recommendation: accepting or refusing an action of
  the plan has no ticket yet.
