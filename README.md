# Jarvis

Agentic analysis of a company balance sheet: the user uploads the balance sheet (PDF),
agents say what is good, what is bad and what to do, each finding with its source, and
the report export waits for a human approval. Once the analysis is done, the user can ask
written questions about the report to a read-only assistant. Built with Together AI (Groq
still possible), FastAPI, React and Streamlit (fallback screen).

## Project structure

```
backend/
  agents/             Agents, orchestrator, saved analyses, report, report chat (see agents/README.md)
  api.py              API of the React screen (FastAPI, 127.0.0.1:8000)
  api_session.py      The one analysis (and its chat conversation) kept in memory by the API
  app.py              Streamlit analysis screen (fallback)
  analysis_view.py    What the screens show, as pure functions
  externals_api/      HTTP clients of public APIs (standard library, no key)
  tools/              Tools given to the agents (tables, RAG, calculator, sector benchmark)
  llm_agent.py        LLM / VLM / STT calls
  user_interface.py   Streamlit chat (part 1)
  requirements.txt
frontend/             React + TypeScript + Vite analysis screen
data/                 Fictitious balance sheet and demo data
docs/                 Architecture, decisions, demo script, API contract (see Documentation)
jarvis_tests/         pytest suite (no network, fake LLM)
.env.example          Environment variables template
CONTRIBUTING.md       Workflow and conventions
```

## Setup (Windows PowerShell)

Python 3.11+ and Node.js 20.19+ or 22.13+ (required by Vite 8 and ESLint 10). From the repo root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-rag.txt
Copy-Item .env.example .env      # then fill in TOGETHER_API_KEY in .env
cd frontend
npm ci
cd ..
```

The analysis needs the key of the chosen provider in `.env`: `TOGETHER_API_KEY` (default) or,
with `LLM_PROVIDER=groq`, `GROQ_KEY`. The fictitious example and saved analyses work without
any key.

### LLM provider and models (JAR-02)

`LLM_PROVIDER` chooses the provider: `together` (default) or `groq`. Only its key is required.
Every model and `max_tokens` is set in `backend/config.py` and can be overridden in `.env`
(all variables, with their default values: `.env.example`; details: docs/DECISIONS.md, D18).

| Role | Variable | Default on Together |
|---|---|---|
| Agents (Bilan, Benchmark) | `LLM_MODEL` | `Qwen/Qwen4-Max` |
| Orchestrator, Synthèse, chat | `LLM_MODEL_ORCHESTRATEUR`, `LLM_MODEL_SYNTHESE`, `LLM_MODEL_CHAT` | same as `LLM_MODEL` |
| Research (Interne agent) | `LLM_MODEL_RECHERCHE` | `thinkingmachines/Inkling-2-Small` |
| Image (next ticket) | `LLM_MODEL_IMAGE` | `deepseek-ai/DeepSeek-V4.1-Flash-1017` |
| Fallback of a failed call | `LLM_FALLBACK_MODEL` (empty = no fallback) | `deepseek-ai/DeepSeek-V4.1-Flash-1017` |
| Speech, dictation (next tickets) | `TTS_MODEL` + `TTS_VOICE`, `STT_MODEL` + `STT_LANGUAGE` | `hexgrad/Kokoro-82M` + `ff_siwis`, `openai/whisper-large-v3` + `fr` |

`max_tokens` per role on Together (`LLM_MAX_TOKENS_<ROLE>`): 4096 for the agents, the
orchestrator, the research role and Synthèse, 2048 for the chat and for the final call of an
agent in final mode (Qwen4 Max spends `max_tokens` on its reasoning). Groq keeps its values.
Every model call writes one log line, numbers and identifiers only:
`llm_call provider=… role=… model=… ttft_ms=… total_ms=… prompt_tokens=… completion_tokens=… finish_reason=…`.
Durations are logged the same way: `tool_call tool=… agent=… duration_ms=… ok=…` per tool call,
`agent_done agent=… duration_ms=… llm_calls=…` per agent run, and `duration_ms` in `analysis_done`.
`agent_last_turn agent=… turn=…` marks the last allowed turn of an agent (only recording is offered),
`english_words_replaced agent=… count=…` the English words replaced in its text (D19).

**Privacy: prompts go to third parties.** Together serves some models as « passthrough »
models: the request (prompt, extracted PDF text, tool results) is forwarded to the third-party
provider that hosts the model. The organization must allow passthrough models in its Together
settings (otherwise every call gets HTTP 403, shown as « Accès refusé au modèle »). Only upload
fictitious data.

`backend\requirements-rag.txt` adds `sentence-transformers` (with PyTorch) for
the agents' internal search (`rechercher_rag`).
The multilingual model (about 470 MB) is downloaded on the first search:
run one search before the demo so it is cached. The API (`python backend/api.py`)
starts loading it in the background as soon as it starts, so the first search
does not wait for it (about 23 s measured on 2026-12-01 with the model cached).
Once it is cached, set `JARVIS_EMBEDDINGS_OFFLINE=1` in `.env` (see `.env.example`):
the model is then read from the local cache only, with no request to huggingface.co.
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

Open http://127.0.0.1:5173. Stop each terminal with `Ctrl+C`.

For the demo, a production build served the same way (same address, same proxy):

```powershell
cd frontend
npm run build
npm run preview
```

Notes:

- Use http://127.0.0.1:5173 or http://localhost:5173: the API refuses any other origin.
- One analysis took about 3 minutes on the free Groq tier (8 000 tokens per minute); its
  duration on Together is still to be measured (`llm_call` log lines). It is never retried
  automatically. If the provider limit is reached, wait a moment and start it again
  yourself, or click « Charger une analyse » in the top bar to show a saved analysis (no
  model call).
- The uploaded PDF is never written to disk. Its extracted text stays in the API memory
  until the next analysis, until another analysis is loaded, or until the API stops, so the
  chat can read it again. That text is sent to the LLM provider (Together, and through it the
  host of a passthrough model) for the analysis, and again each time the chat reads a part of
  it: only upload fictitious data (the demo balance sheet is fictitious).
- The API keeps the current analysis and its chat conversation in memory: reloading the
  page resumes them, restarting the API clears them.

## Screen layout

- **Top band** (dark blue): the toolbar, then the summary of the current screen.
  - Toolbar, right of « Jarvis »: « Nouveau bilan » (after an analysis), « Déposer un PDF »
    (click, or drop the PDF on it), « Lancer l'analyse », « Charger une analyse » (saved
    JSON) and « Enregistrer l'analyse » (saved JSON, once an analysis can be saved). On the
    welcome screen, the PDF is dropped in the large zone of the page, which has its own
    « Lancer l'analyse » button.
  - Summary: on results, the title only counts the findings (« 3 points de vigilance,
    2 points forts et 2 actions proposées. »), with links to the three sections and the
    « Interroger Jarvis » button on the right. While an analysis runs: the elapsed time.
- **Analysis running**: one sentence in client words for what Jarvis does now (« Je lis votre
  bilan… », « Je consulte les données internes… »), built only from the real progress events
  of the API, then the finished steps, ticked. No provider name, no model call count.
- **Note** (white, the only part that scrolls): first the alerts (stopped analysis with a
  readable title, message and action per error code, partial analysis, refused file), so
  they are seen without scrolling, even at 1280 x 720. Tool errors the agents got past are
  not alerts. Then « Ce qui va mal », « Ce qui va bien », « Quoi faire » (figure in the
  margin, source, formula, agent, « Fictif » badge on findings from demo data), the
  synthesis and limits, and « Détails techniques », folded by default: the trace of the
  agents and tools, with the errors in the trace. « Détails techniques » is shown only when
  the address has `?debug=1` (http://127.0.0.1:5173/?debug=1); without it, nothing is
  rendered and nothing mentions it. The « Analyse partielle » notice is always shown.
- **Decision bar**, under the note (never over it), while there is a human decision:
  « Votre accord est requis pour générer le rapport », « Refuser » / « Approuver et
  générer ». Approved, it offers « Télécharger le rapport (Markdown) »;
  rejected, it says that no report is made. Below 900 px it comes after the note.
- While an analysis, a loading, a decision or a chat question runs, the same buttons as
  before are locked.

## Chat about the report

Once results are shown, the « Interroger Jarvis » button (top band, right) opens a side panel
that answers written questions about the analysis (French, text only, no streaming). The panel
is not modal: on a wide screen (1 100 px or more) it becomes a third column and the report
narrows; on a narrow screen it takes the whole screen. Closing it (button or Escape) keeps the
conversation, the draft and a pending question; an answer that arrives while it is closed is
signalled on the button. Details: docs/API_CONTRACT.md (« Chat about the
finished analysis ») and docs/DECISIONS.md (D14).

- Guaranteed by the code: the assistant only has `lire_document` (only after an analysis
  run by the API, not for a saved one), `calculer` and `rechercher_rag`. It cannot record
  or change a finding, approve, reject or export: human approval stays a click.
- Asked by its prompt only (not checked by the code): answer in French, cite sources, flag
  fictitious data, say when the information is not available instead of making it up.
- One question at a time (1 000 characters max). While it runs, launching, loading and
  approving are locked. Not available while an analysis runs or after a failed analysis.
- It uses its own provider (chat role): a failed call may be retried twice (Groq SDK or
  Together provider), the application never resends the question. If the provider limit is
  still reached, a readable message is shown and the question stays in the input field.

## External source: sector ratios (Benchmark agent)

The Benchmark agent compares the company to the **real** ratios of its sector: the INPI-BCE
sector ratios published on data.economie.gouv.fr (dataset `ratios_inpi_bce_sectors`, public,
no key, address written in the code, nothing in `.env`). Details: docs/DECISIONS.md (D17).

- The balance sheet gives no APE or NAF code: the agent reads the « Activité : » sentence
  (`lire_activite`) and proposes a NAF rev. 2 code (46.69C for the demo company). The tool
  checks its format and only sends its four-digit class (4669); the findings say « code NAF
  proposé par l'agent d'après l'activité du bilan (non officiel) ».
- One request per NAF class (5 s timeout, one attempt, kept 24 h in memory). The agent gets
  one row: margins and customer / supplier delays in quartiles, and the source to cite, e.g.
  « Ratios INPI-BCE par secteur, data.economie.gouv.fr, classe NAF 4669, exercice AAAA, CA
  2M-10M, N entreprises ». The exercice is the latest one that has the company's revenue band;
  the data is several years older than the balance sheet.
- **Source unavailable** (timeout, network, HTTP error, unreadable answer, class absent): there
  is no fictitious fallback. The agent records no comparison and says so in its summary; the
  analysis is not marked incomplete. The log gets `benchmark_unavailable reason=<code>`
  (no address, no data).
- **Licence**: to be confirmed before the demo (expected: Etalab Licence Ouverte, which asks to
  cite the source). No real data is copied in the repo; the tests use invented answers.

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
.\.venv\Scripts\python.exe -m pytest -q     # 1077 tests, no network
cd frontend
npm run lint
npm run build
cd ..
```

Demo balance sheet: `.\.venv\Scripts\python.exe backend\make_bilan_pdf.py` regenerates `data\bilan.pdf` (`--check` only compares, 0 = up to date).

Live end-to-end check with the real Groq model (uses Groq quota, not updated for Together):
`.\.venv\Scripts\python.exe backend\try_orchestrator.py --document data\bilan.pdf`.
Together models check (JAR-02 measuring script): `.\.venv\Scripts\python.exe backend\try_together.py`.

## CI

GitHub Actions runs on every PR to `develop` and `main`: ruff (lint), pytest, frontend
build (`npm ci && npm run build`) and a secrets scan (gitleaks).

## Decisions

All decisions, with their limits: [docs/DECISIONS.md](docs/DECISIONS.md).

- LLM provider: Together AI by default, Groq still possible (`LLM_PROVIDER`), one model per
  role, streamed calls, fallback model (D18). Speech and dictation models are configured;
  their endpoints come with the next tickets.
- React screen: a thin FastAPI layer over the existing analysis code, local only
  (127.0.0.1, CORS and Origin limited to the local frontend, `X-Jarvis` header on POST).
  Human approval is enforced by the API. See docs/API_CONTRACT.md.

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): diagrams, agents and tools, why it is agentic,
  guardrails (code vs prompt), current limits
- [docs/DECISIONS.md](docs/DECISIONS.md): decision log (context, choice, consequence, limit)
- [docs/DEMO.md](docs/DEMO.md): 5-minute demo script, checklist and fallback plan
- [docs/API_CONTRACT.md](docs/API_CONTRACT.md): API contract shared by backend and frontend
- [backend/agents/README.md](backend/agents/README.md): how to write a tool or an agent

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).
