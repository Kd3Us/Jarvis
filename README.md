# Jarvis

Agentic analysis of a company balance sheet: the user uploads the balance sheet (PDF),
agents say what is good, what is bad and what to do, each finding with its source, and
the report export waits for a human approval. Built with Groq, FastAPI, React and
Streamlit (fallback screen).

## Project structure

```
backend/
  agents/             Agents, orchestrator, saved analyses, report (see agents/README.md)
  api.py              API of the React screen (FastAPI, 127.0.0.1:8000)
  api_session.py      The one analysis kept in memory by the API
  app.py              Streamlit analysis screen (fallback)
  analysis_view.py    What the screens show, as pure functions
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
Copy-Item .env.example .env      # then fill in GROQ_KEY in .env
cd frontend
npm ci
cd ..
```

The analysis needs `GROQ_KEY` in `.env`. The fictitious example and saved analyses
work without any key.

`backend\requirements-rag.txt` adds `sentence-transformers` (with PyTorch) for
the agents' internal search (`rechercher_rag`).
The multilingual model (about 470 MB) is downloaded on the first search:
run one search before the demo so it is cached. The tests do not need it
(they use a fake embedder).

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
- One analysis takes about 3 minutes on the free Groq tier (8 000 tokens per minute).
  It is never retried automatically. If the quota is reached, wait one minute and
  start it again yourself, or click « Essayer avec l'exemple fictif » (no model call).
- The uploaded PDF stays in memory; nothing is written to disk. Its extracted text is sent
  to Groq for the analysis: only upload fictitious data (the demo balance sheet is fictitious).
- The API keeps the current analysis in memory: reloading the page resumes it,
  restarting the API clears it.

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
.\.venv\Scripts\python.exe -m pytest -q     # 548 tests, no network
cd frontend
npm run lint
npm run build
cd ..
```

Live end-to-end check with the real model (uses Groq quota):
`.\.venv\Scripts\python.exe backend\try_orchestrator.py --document data\bilan.pdf`.

## CI

GitHub Actions runs on every PR to `develop` and `main`: ruff (lint), pytest, frontend
build (`npm ci && npm run build`) and a secrets scan (gitleaks).

## Decisions

All decisions, with their limits: [docs/DECISIONS.md](docs/DECISIONS.md).

- TTS: on hold, Groq only for now (LLM, VLM, STT). See JAR-02.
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
