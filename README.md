# Jarvis

Multimodal conversational assistant (text, image, voice), built with Streamlit and Groq.

## Project structure

```
backend/
  llm_agent.py        LLM / VLM / STT calls
  user_interface.py   Streamlit interface (temporary)
  prompts/system.md   System prompt
  requirements.txt
frontend/             Vite frontend (coming in JAR-08)
.env.example          Environment variables template
CONTRIBUTING.md       Workflow and conventions
```

## Setup

1. Python 3.11+ and a virtual environment.
2. `pip install -r backend/requirements.txt`
3. For the agents' internal search (`rechercher_rag`): `pip install -r backend/requirements-rag.txt`.
   It adds `sentence-transformers` (with PyTorch). The multilingual model (about 470 MB) is
   downloaded on the first search: run one search before the demo so it is cached.
   The tests do not need it (they use a fake embedder).
4. Copy `.env.example` to `.env` and fill in `GROQ_KEY`.

## Run

```
streamlit run backend/user_interface.py
```

### Frontend (dev)

```
cd frontend
npm install
npm run dev
```

The dev server runs on http://localhost:5173 and proxies `/api` to the backend on http://localhost:8000.


## CI

GitHub Actions runs on every PR to `develop` and `main`: ruff (lint), pytest, frontend build (once `frontend/` exists) and a secrets scan (gitleaks).

## Decisions

- TTS: on hold, Groq only for now (LLM, VLM, STT). See JAR-02.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).