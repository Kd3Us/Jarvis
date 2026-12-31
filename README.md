# Echo

Formerly known by its code name, Jarvis (renamed in ticket CTR-06).

Agentic analysis of a company balance sheet: the user uploads the balance sheet (PDF),
agents say what is good, what is bad and what to do, each finding with its source, and
the report export waits for a human approval. Once the analysis is done, the user can ask
written questions about the report to a read-only assistant. Built with Together AI (default
LLM provider; Groq is the alternative provider), FastAPI, React and Streamlit (fallback screen).

## Project structure

```
backend/
  agents/             Agents, orchestrator, saved analyses, report, report chat (see agents/README.md)
  api.py              API of the React screen (FastAPI, 127.0.0.1:8000)
  api_session.py      The one analysis (and its chat conversation) kept in memory by the API
  chat_events.py      The chat answer sent word by word (server-sent events)
  app.py              Streamlit analysis screen (fallback)
  analysis_view.py    What the screens show, as pure functions
  analysis_v2.py      The result in the CTR-02 format, asked for by the React screen (?contract=2)
  extraction/         Tables of the PDF to a normalized balance sheet (CTR-01)
  indicators/         Indicators computed by the code from that balance sheet
  config.py           LLM provider, model per role, max_tokens per role (the only place naming a model)
  providers/          LLM providers: Together (default), Groq (alternative), factory per role
  prompts/            System prompts of the orchestrator, the Bilan agent and the chat
  services/           Error translation, generation parameters, history, retry helpers, company lookup,
                      reading of the balance sheet before the agents (balance_sheet_reader.py)
  externals_api/      HTTP clients of public APIs (standard library, no key)
  tools/              Tools given to the agents (tables, RAG, calculator, sector benchmark)
  llm_agent.py        Groq conversation agent of the part 1 Streamlit chat (kept for now)
  user_interface.py   Streamlit chat (part 1)
  requirements*.txt   Runtime (requirements.txt), tests and lint (-dev), embeddings (-rag)
frontend/             React + TypeScript + Vite analysis screen
data/                 Fictitious balance sheet and demo data
docs/                 Architecture, decisions, demo script, API contract (see Documentation)
jarvis_tests/         pytest suite (no network, fake LLM); keeps the former code name, see below
model_benchmark/      Same tasks for every candidate model (run by hand, paid)
.env.example          Environment variables template
CONTRIBUTING.md       Workflow and conventions
```

## Setup (Windows PowerShell)

Python 3.11+ (CI uses 3.11) and Node.js 20.19+ or 22.13+ (required by Vite 8 and ESLint 10).
From the repo root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-rag.txt
Copy-Item .env.example .env      # then fill in TOGETHER_API_KEY in .env
cd frontend
npm ci                           # installs exactly package-lock.json; npm install also works
cd ..
```

`requirements-dev.txt` includes `requirements.txt` plus pytest, ruff and httpx;
`requirements-rag.txt` includes `requirements.txt` plus `sentence-transformers` (see below).

**Adding or changing a frontend dependency needs npm 11.6 or newer** (`npm -v`). Older npm
versions (10.x, and 11.0 to 11.5) crash with « Cannot read properties of null (reading
'edgesOut') » while resolving the optional peer dependencies Vite 8 declares (npm bug
[npm/cli#9787](https://github.com/npm/cli/issues/9787)). Without upgrading the global npm:
`npx --yes npm@11.21.2 install --save-exact <package>@<version>`. `npm ci` is not affected: it
reads `package-lock.json` as is (checked with npm 10.8.2, the version of Node 20 in CI, and 11.1.0).

The analysis needs the key of the chosen provider in `.env`: `TOGETHER_API_KEY` (default
provider) or, with the alternative provider `LLM_PROVIDER=groq`, `GROQ_KEY`. Loading a saved
analysis (« Charger une analyse ») works without any key.

### LLM provider and models (JAR-02)

`LLM_PROVIDER` chooses the provider: `together` (default) or `groq` (alternative provider). Only
its key is required. Every role below runs on the chosen provider, except the voice (last line), always on
Together: it needs `TOGETHER_API_KEY`.
Every model and `max_tokens` is set in `backend/config.py` and can be overridden in `.env`
(all variables, with their default values: `.env.example`; details: docs/DECISIONS.md, D18).
The two providers compared, SDK or API, and how to add another: [docs/PROVIDERS.md](docs/PROVIDERS.md).

| Role | Variable | Default on Together |
|---|---|---|
| Agents (Bilan, Benchmark) | `LLM_MODEL` | `deepseek-ai/DeepSeek-V4.1-Flash-1017`; when it fails, the research model answers ([D64](docs/decisions/D64-default-model.md)) |
| Orchestrator, Synthèse, chat | `LLM_MODEL_ORCHESTRATEUR`, `LLM_MODEL_SYNTHESE`, `LLM_MODEL_CHAT` | same as `LLM_MODEL` |
| Research (Interne agent) | `LLM_MODEL_RECHERCHE` | `thinkingmachines/Inkling-2-Small` |
| Question about an image (REV-02) | `LLM_MODEL_IMAGE` | `deepseek-ai/DeepSeek-V4.1-Flash-1017` |
| Fallback of a failed call | `LLM_FALLBACK_MODEL` (empty = no fallback) | `deepseek-ai/DeepSeek-V4.1-Flash-1017` |
| Speech, dictation (`/api/voice/*`) | `TTS_MODEL` + `TTS_VOICE`, `STT_MODEL` | `hexgrad/Kokoro-82M` + `ff_siwis`, `openai/whisper-large-v3` (always French) |

`max_tokens` per role on Together (`LLM_MAX_TOKENS_<ROLE>`): 4096 for the agents, the
orchestrator, the research role, Synthèse and the final call of an agent in final mode
([D65](docs/decisions/D65-last-answer-limit.md)), 2048 for the chat. These values are high because
a model may spend `max_tokens` on its reasoning. On Groq: 4096 for the
agents, the orchestrator and Synthèse, 1500 for research, 1024 for the chat, 900 for the final call.
Every model call writes one log line, numbers and identifiers only:
`llm_call provider=… role=… model=… ttft_ms=… total_ms=… prompt_tokens=… completion_tokens=… finish_reason=…`.
Durations are logged the same way: `tool_call tool=… agent=… duration_ms=… ok=…` per tool call,
`agent_done agent=… duration_ms=… llm_calls=…` per agent run, and `duration_ms` in `analysis_done`.
`agent_last_turn agent=… turn=…` marks the last allowed turn of an agent (only recording is offered),
`english_words_replaced agent=… count=…` the English words replaced in its text (D19).

**Privacy: prompts go to third parties.** Together serves some models as « passthrough »
models: the request (prompt, extracted PDF text, tool results, attached image) is forwarded to the third-party
provider that hosts the model. The organization must allow passthrough models in its Together
settings (otherwise a call to one gets HTTP 403, « Accès au service d’analyse refusé » on the screen). The default models are
chosen to work without it ([D64](docs/decisions/D64-default-model.md)). Only upload
fictitious data.

`backend\requirements-rag.txt` adds `sentence-transformers` (with PyTorch) for
the agents' internal search (`rechercher_rag`).
The multilingual model (about 470 MB) is downloaded on the first search:
run one search before the demo so it is cached. The API (`python backend/api.py`)
starts loading it in the background as soon as it starts (24 s and 105 s in two real runs with the
model cached; log line `rag_preload_done duration_ms=…`). A search that arrives before the
preload ends waits for it, so start the API two minutes before the first analysis.
Once it is cached, set `ECHO_EMBEDDINGS_OFFLINE=1` in `.env` (see `.env.example`):
the model is then read from the local cache only, with no request to huggingface.co.
The former name `JARVIS_EMBEDDINGS_OFFLINE` is still read when `ECHO_EMBEDDINGS_OFFLINE`
is absent or empty; any non-empty value of the Echo variable wins.
The tests do not need it (they use a fake embedder).

## Run the React analysis screen (Windows PowerShell)

Two terminals, both opened at the repo root.

Terminal 1, the API (listens on 127.0.0.1:8000 only):

```powershell
.\.venv\Scripts\python.exe backend\api.py
```

Terminal 2, the frontend:

```powershell
cd frontend
npm run dev
```

Open http://127.0.0.1:5173. Stop each terminal with `Ctrl+C`. Vite listens on
127.0.0.1:5173 only (`strictPort`: it stops instead of taking another port) and proxies
`/api` to the API.

To see the « Détails techniques » section (trace of the agents and tools), open
http://127.0.0.1:5173/?debug=1. Without `?debug=1` it is not rendered at all.

To work on the report screen without the API nor any model call, open
http://127.0.0.1:5173/?fixture=v2 with `npm run dev` (UX-01, D26): the screen shows the CTR-02
example `jarvis_tests/fixtures/analysis_v2.json` under a « Mode fixture (développement) »
notice, with validation, saving and chat disabled. A production build (`npm run build`,
`npm run preview`) ignores the parameter: the fixture is not in `dist/`, which `npm test` checks.

For the demo, a production build served the same way (same address, same proxy):

```powershell
cd frontend
npm run build
npm run preview
```

Notes:

- Use http://127.0.0.1:5173 or http://localhost:5173: the API refuses any other origin.
- One analysis takes from 42 s to 2 minutes on Together (two analyses measured on 2026-12-27: 42 s, and 118 s right
  after the start of the API; 18 model calls, 82 000 and 92 000 tokens, less than $0.04 each; docs/DECISIONS.md, D36).
  The former default model took 100 to 130 s and cost $0.13 to $0.17 (D18). An analysis is never
  retried automatically. If the provider limit is reached, wait a moment and start
  it again yourself, or click « Charger une analyse » in the top bar to show a saved
  analysis (no model call).
- A scan is refused, even when a program added a text to it (DAT-10, D58): upload the PDF exported by the accounting software.
- The analysis starts by reading the amounts of the balance sheet in the tables of the PDF (INT-01, D36):
  the model says which line is which, the code reads the numbers and computes the indicators. If this
  reading fails, the analysis goes on from the text of the PDF and « Limites » say why.
- The uploaded PDF is never written to disk. It stays in the API memory with its extracted text
  until the next analysis, until another analysis is loaded, or until the API stops, so the
  screen can open a cited page and the chat can read the text again. That text is sent to the LLM provider (Together, and through it the
  host of a passthrough model) for the analysis, and again each time the chat reads a part of
  it: only upload fictitious data (the demo balance sheet is fictitious).
- The API keeps the current analysis and its chat conversation in memory: reloading the
  page resumes them, restarting the API clears them. After 24 hours at most the API deletes
  them ([docs/PRIVACY.md](docs/PRIVACY.md)), and the screen warns one hour before; `ECHO_RETENTION_HOURS` can make it shorter.

## Screen layout

- **Top band** (dark blue): the toolbar, then the summary of the current screen.
  - Toolbar, right of « Echo »: « Nouveau bilan » (after an analysis), « Déposer un PDF »
    (click, or drop the PDF on it), « Lancer l'analyse », « Charger une analyse » (a file
    saved before) and « Enregistrer l'analyse » (the project file, once an analysis can be saved: a window says first what it
    holds, [D70](docs/decisions/D70-project-file-on-screen.md)). On the
    welcome screen, the PDF is dropped in the large zone of the page, which has its own
    « Lancer l'analyse » button.
  - Summary: on results, the title only counts the findings (« 3 points de vigilance,
    2 points forts et 2 actions proposées. »), with one button per count that opens its tab.
    While an analysis runs: the elapsed time.
- **Analysis running**: one sentence in client words for what Echo does now (first « Je relève les
  montants de votre bilan… », then « Je lis votre bilan et calcule vos ratios financiers… », and for the demo « Je
  consulte les données internes… »), built only from the real progress events
  of the API, then the finished steps, ticked. No provider name, no model call count.
- **Note** (white, the only part that scrolls): first the alerts (stopped analysis with a
  readable title, message and action per error code, partial analysis, refused file), so
  they are seen without scrolling, even at 1280 x 720. Tool errors the agents got past are
  not alerts. Then the report in five tabs (UX-01, D26): « Ce qui va mal » (open first),
  « Ce qui va bien », « Quoi faire », « Tableau de bord » (key figures and charts, UX-02,
  [D48](docs/decisions/D48-dashboard.md)) and « Rapport final » (the synthesis). Each finding shows
  the essential first, its figure in the margin, its sentence and the « Fictif » badge on
  findings from demo data. « Vérifier ce chiffre » opens the detail: for a figure « Calculé » by the code,
  its formula, the amounts used and their page in the PDF, which a click opens with the line highlighted (UX-04,
  [D55](docs/decisions/D55-cited-page.md)); for the others, the source and the agent. The tabs
  follow the WAI-ARIA pattern (←/→, Home/End) and scroll sideways on a narrow screen.
  Under the tabs, whatever the tab, « Limites »; then « Détails techniques », folded by default: the trace of the
  agents and tools, with the errors in the trace. « Détails techniques » is shown only when
  the address has `?debug=1` (http://127.0.0.1:5173/?debug=1); without it, nothing is
  rendered and nothing mentions it. The « Analyse partielle » notice is always shown.
- **« Et si… ? »** (UX-09, [D54](docs/decisions/D54-simulation.md)), folded under the tabs: four sliders (selling price,
  quantities, purchase cost, other costs) and the two margins they would give, beside those of the balance sheet. The
  server computes, without a model; nothing changes in the analysis nor in the report. It also works on a loaded project, not
  on an analysis saved before the project file: that older file does not have the lines of the balance sheet.
- **Decision bar**, under the note (never over it), while there is a human decision:
  « Votre accord est requis pour générer le rapport », « Refuser » / « Approuver et
  générer ». Approved, it offers « Télécharger le rapport (Markdown) »;
  rejected, it says that no report is made. Below 900 px it comes after the note.
- **Report for the bank** (UX-11, [D49](docs/decisions/D49-bank-report.md)): once the report is approved, « Imprimer ou
  enregistrer en PDF », in « Rapport final », opens the print window of the browser on a simple A4 document. Nothing is
  sent. The state of the approval is on every page, and « Contient des données fictives » when the document says itself that its
  company is invented and a SIREN is typed. Before the approval, a print
  from the menu of the browser gives an empty document that says so.
- While an analysis, a loading, a decision or a chat question runs, the same buttons as
  before are locked.

## Chat about the report

Once results are shown, the round « Interroger Echo » button (bottom right of the screen)
opens a floating panel above it that answers questions about the analysis, in French: typed or
dictated, with the answer shown while it is written, and read aloud on demand. The panel is not modal: the note and the toolbar stay usable; below
600 px it takes the whole width. Closing it (button or Escape) keeps the conversation, the
draft and a pending question; an answer that arrives while it is closed is signalled on the
button (« Réponse prête »). Details: docs/API_CONTRACT.md (« Chat about the finished
analysis ») and docs/DECISIONS.md (D14).
A question can also be dictated, in French, with the microphone of the field: the text is shown
first, to be read and corrected ([D41](docs/decisions/D41-dictation-screen.md)).

**« Parler avec Echo »** opens a live conversation, in French (VOI-06, [D67](docs/decisions/D67-voice-conversation.md)): what the
user says is written as he speaks and leaves by itself after 1.5 s of silence, Echo answers aloud, and stops to listen when he speaks
over it. A headset is better: with loudspeakers, Echo can hear itself. The microphone stays open until « Terminer la conversation », and
every voice near it goes to the dictation service ([PRIVACY.md](docs/PRIVACY.md)). With `?debug=1` in the address, the screen also says
how long each answer took.

- Before the first question, up to three are suggested. They come from the findings of the
  analysis on the screen, by rules and without a model call
  ([D53](docs/decisions/D53-suggested-questions.md)). A click fills the field, Enter sends.
- Guaranteed by the code: the assistant only has `lire_document` (only after an analysis
  run by the API, not for a saved one), `calculer` and, for the demo, `rechercher_rag`: no new
  analysis of another balance sheet uses the invented customers and e-mails of `data/internal`
  ([D66](docs/decisions/D66-demo-data.md)). It cannot record
  or change a finding, approve, reject or export: human approval stays a click.
- Asked by its prompt only (not checked by the code): answer in French, cite sources, flag
  fictitious data, say when the information is not available instead of making it up.
- One question at a time (1 000 characters max). While it runs, launching, loading and
  approving are locked. Not available while an analysis runs or after a failed analysis.
- It uses its own provider (chat role): a failed call may be retried twice (Groq SDK or
  Together provider), the application never resends the question. If the provider limit is
  still reached, a readable message is shown and the question stays in the input field.

### A question about an image (REV-02)

The picture button of the field attaches a photo or a capture (JPEG, PNG or WebP, 30 MB at most), and so does Ctrl+V in the panel
(UX-12, [D68](docs/decisions/D68-pasted-image.md)). While it is attached, the
questions are about it, and a separate call answers (`LLM_MODEL_IMAGE`, `LLM_MAX_TOKENS_IMAGE`: the limit of the chat by default),
which does not know the analysis. **No figure of the analysis ever comes from an image**, and the chat about the analysis does
not know what was read in one: the code separates them. Each answer ends with a reminder that a model can misread. **The photo
leaves the computer**: it is sent to the provider of the models with each question, and the screen says so. Decision:
[D62](docs/decisions/D62-image-questions.md).

Two choices, with their reasons:

- **Size**: the browser draws the image again before sending it, 2,048 pixels at most on its longest side, in JPEG. In our trial, a
  photo of 8.5 MB became 0.8 MB. Together bills no more tokens than for 1,120 pixels, and the hidden data of the photo (place, date)
  stays on the computer. This should suit a receipt or a part of a page (to check with a real model); for a whole page with
  small print, take the photo closer.
- **History**: one image only is sent, the one attached now. The earlier questions, three at most, are sent as text, with
  « [image envoyée précédemment] » in the place of their image. The image stays in the page and comes with each question, so
  the user never attaches it twice, and the API keeps nothing of it.

## External source: sector ratios (Benchmark agent)

The Benchmark agent compares the company to the **real** ratios of its sector: the INPI-BCE
sector ratios published on data.economie.gouv.fr (dataset `ratios_inpi_bce_sectors`, public,
no key, address written in the code, nothing in `.env`). Details: docs/DECISIONS.md (D17).

- The balance sheet gives no APE or NAF code: the agent reads the « Activité : » sentence
  (`lire_activite`) and proposes a NAF rev. 2 code. The tool checks its format and only sends
  its four-digit class; the findings say « code NAF proposé par l'agent d'après l'activité du
  bilan (non officiel) ». A code typed in « Code NAF », or read in the official directory from the SIREN (D31), is used
  instead. A new code (NAF 2025, given by the directory from January 2027) is converted with the table of the Insee, and the
  user picks his activity when it leads to several ([D63](docs/decisions/D63-naf-2025.md)). For example,
  the demo company, Sorvenac Distribution SAS (fictitious, DAT-11), is typed `46.39B` (class 4639).
- Under « Code NAF » the screen shows what the code means and the closest activities, each one with its reason
  (BEN-02, [D56](docs/decisions/D56-close-activities.md)): same class, same group, or same division with a word in
  common. The comparison stays on the class of the code. When the source has nothing for this class, « Limites » proposes
  up to three codes of other classes to try.
- Two cautions are written by the code ([D73](docs/decisions/D73-sector-cautions.md)). The reserve of a finding says when the median of
  the year is unusual, with those of the years before. The gross margin is compared for the companies that resell goods only.
- One request per NAF class (5 s timeout, one attempt, kept 24 h in memory). The agent gets
  one row: the gross and net margins in quartiles (no delay, D33), and the source to cite, e.g.
  « Ratios INPI-BCE par secteur, data.economie.gouv.fr, classe NAF 4639, exercice AAAA, CA
  2M-10M, N entreprises ». The exercice is the latest complete one that has the company's revenue band;
  the data is several years older than the balance sheet.
- When the balance sheet was read from the PDF (D36), the comparison is made by the code (D33): the
  margins of the company, their gap to the median, their place in the quartiles and the side of the
  finding (« Ce qui va mal » under the median). The model only writes the sentence.
- **Source unavailable** (timeout, network, HTTP error, unreadable answer): a dated local copy of
  the real rows answers for two classes, 4639 (the demo) and 4669, and « Limites » say so (D32).
  For another class, or a class absent from the source, there is no fictitious fallback: no comparison is recorded and the
  analysis is not marked incomplete. The log gets `benchmark_unavailable reason=<code>`
  (no address, no data).
- **Licence**: Licence Ouverte v2.0 (Etalab), read on 2026-12-27. It asks to cite the source and the date of its
  last update: both are in [data/sector/README.md](data/sector/README.md).

## Fallback: Streamlit screen

```powershell
.\.venv\Scripts\python.exe -m streamlit run backend\app.py
```

Part 1 chat (unchanged):

```powershell
.\.venv\Scripts\python.exe -m streamlit run backend\user_interface.py
```

## Checks

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest -q     # 5321 tests on 2026-12-29, no network, no key
cd frontend
npm run lint
npm run build
npm test                                     # after the build: node --test (also checks dist/), then Vitest (D27)
cd ..
```

`npm test` (D13, D26, D27) runs two suites. Node's own test runner checks what has no screen: the display model of the
report (v1 and v2), the formatting, the keyboard moves of the tabs, the `?fixture=v2` flag, and the absence of the fixture from the
production build. Vitest checks the React components in a simulated page (`frontend/tests/components/`). What such a page cannot
tell is checked by hand in a browser: the layout, a narrow screen, the sound.

The test folder is still named `jarvis_tests/`, after the former code name: renaming it would
touch `pytest.ini`, every link to a test in the docs and the history of each test file, for no
change in behaviour. Saved analyses written before the rename (format
`jarvis-analyse-enregistree`) still load; new saves use `echo-analyse-enregistree`.

Demo balance sheet: `.\.venv\Scripts\python.exe backend\make_bilan_pdf.py` regenerates `data\bilan.pdf` (`--check` only compares, 0 = up to date).
The same accounts printed in three other ways are in `jarvis_tests/fixtures/layouts/`
(`jarvis_tests\layout_pdfs.py`): what is read in each of them, and what is not, is measured in
[docs/EXTRACTION_MATRIX.md](docs/EXTRACTION_MATRIX.md) (DAT-03).

Live end-to-end check, only with the alternative provider Groq (needs `GROQ_KEY`, uses Groq
quota; the script is not updated for Together):
`.\.venv\Scripts\python.exe backend\try_orchestrator.py --document data\bilan.pdf`.
With Together, run a real analysis from the React screen and read the `llm_call` and
`analysis_done` log lines of the API terminal.

## CI

GitHub Actions runs on every PR and every push to `develop` and `main`: ruff (lint), pytest
(Python 3.11, `requirements-dev.txt`, no embeddings model), frontend build and tests
(`npm ci && npm run build && npm test`, Node 20) and a secrets scan (gitleaks).

## Decisions

All decisions, with their limits: [docs/DECISIONS.md](docs/DECISIONS.md) (D1 to D36), then one file each in
[docs/decisions/](docs/decisions/README.md).

- LLM provider: Together AI by default, Groq as the alternative provider (`LLM_PROVIDER`),
  one model per role, streamed calls, fallback model (D18). Speech and dictation have their own
  models, always on Together: see « Voice API » in [docs/API_CONTRACT.md](docs/API_CONTRACT.md).
- The code, not the model, gives the Benchmark agent the revenue N and writes the « Limites »
  section; the technical trace is hidden unless `?debug=1` (D20).
- The report screen is in tabs and reads both formats of the result, v1 (the default) and v2 (asked for
  by the screen, `?contract=2`, D36), through one display model; the v2 fixture is shown only in
  development (`?fixture=v2`, D26).
- The balance sheet is read before the agents; the code computes the indicators, writes the required
  findings the model leaves out and makes the sentences readable; a failed reading never loses the
  analysis (D36).
- React screen: a thin FastAPI layer over the existing analysis code, local only
  (127.0.0.1, CORS and Origin limited to the local frontend, `X-Echo` header on POST).
  Human approval is enforced by the API. See docs/API_CONTRACT.md.
- « Créances clients en jours de chiffre d'affaires (agrégé) » is an aggregate, never a payment
  behaviour; `calculer` gives the cash tied up or released at constant revenue, computed and
  sourced by the code (D25). Roadmap: per-customer analysis from invoice-level data
  (« facture par facture »).

## Documentation

- [docs/PERSONA.md](docs/PERSONA.md): who Echo is for, what it brings, its weaknesses
- [docs/COST_MODEL.md](docs/COST_MODEL.md): what one year costs per type of user, and how the price is reasoned
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): diagrams, agents and tools, why it is agentic,
  guardrails (code vs prompt), current limits
- [docs/VALUE_AND_IMPACT.md](docs/VALUE_AND_IMPACT.md): the tasks Echo takes over, what the time is for, what could go wrong
- [model_benchmark/README.md](model_benchmark/README.md): the candidate models on the same tasks, how to measure
  them and how the choice is made
- [docs/DECISIONS.md](docs/DECISIONS.md): decision log (context, choice, consequence, limit)
- [docs/PROMPTS_AND_FAILURES.md](docs/PROMPTS_AND_FAILURES.md): how the prompts changed, and what did not work
- [docs/CONFORMITY_REVIEW.md](docs/CONFORMITY_REVIEW.md): Echo against the course subject, step by step, with the gaps
- [docs/DEFENSE_QUESTIONS.md](docs/DEFENSE_QUESTIONS.md): the teacher's 35 questions and our answers, with what is not done
- [docs/DEMO.md](docs/DEMO.md): 5-minute demo script, checklist and fallback plan
- [docs/PRIVACY.md](docs/PRIVACY.md): what is kept, where, for how long, what is sent and what the providers keep
- [docs/API_CONTRACT.md](docs/API_CONTRACT.md): API contract shared by backend and frontend
- [docs/INJECTION_TESTS.md](docs/INJECTION_TESTS.md): prompt injection, what was tried and what stays possible
- [docs/CHECKLIST_INT-01.md](docs/CHECKLIST_INT-01.md): checklist of the whole path on the demo company,
  from the PDF to the report, with the evidence of each point
- [docs/HUMAN_VALIDATION_AUDIT.md](docs/HUMAN_VALIDATION_AUDIT.md): what needs an approval, what never writes, and the proof
- [backend/agents/README.md](backend/agents/README.md): how to write a tool or an agent
- [docs/VOICE_SCENARIO.md](docs/VOICE_SCENARIO.md): why Echo has a voice, and the ten questions of the voice tests

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).
