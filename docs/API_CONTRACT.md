# Jarvis API Contract

> **Not implemented.** This first part (chat, conversations, transcription, speech) is a
> v0.1 draft: `backend/api.py` implements none of these routes except `GET /api/health`.
> The implemented API is the second part, « Balance sheet analysis API (React screen) ».
> The text chat about an analysis that is implemented is not this draft: see « Chat about
> the finished analysis » at the end (`/api/analysis/chat`, no SSE, no image, no voice).

Version: 0.1 (draft). This document is the source of truth shared by backend and frontend.
Any change to a route, schema or event must update this file in the same PR.

## General rules

- Base path: `/api`. The Vite dev server proxies `/api` to the backend.
- Format: JSON (UTF-8), except `/api/transcribe` (multipart) and `/api/chat` (SSE response).
- No authentication in v0.1 (local use). Provider keys live only in the backend `.env`.
- The conversation history is kept server-side, per `conversation_id`, in memory.
- Personal data (voice, images) is never written to disk or logged in raw form.

## Routes

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness check |
| POST | `/api/chat` | Send a message, receive the reply as an SSE stream |
| GET | `/api/conversations/{id}` | Get the visible history of a conversation |
| DELETE | `/api/conversations/{id}` | Clear a conversation ("New conversation") |
| POST | `/api/transcribe` | Speech-to-text for a recorded audio message |
| POST | `/api/speech` | Text-to-speech. **Reserved, not implemented** (TTS on hold, see JAR-02) |

### GET /api/health

Response `200`:

```json
{ "status": "ok" }
```

### POST /api/chat

Request (`application/json`):

```json
{
  "conversation_id": "string | null",
  "text": "string",
  "image": "string | null"
}
```

- `conversation_id`: omit or `null` to start a new conversation. The server returns the id in the first event.
- `text`: required, 1 to 4000 characters (the transcription for voice messages).
- `image`: optional data URL, e.g. `data:image/jpeg;base64,...`. Allowed types: `image/jpeg`, `image/png`. Max 4 MB after base64 encoding.

Response `200` (`text/event-stream`). Events, in order:

```
event: meta
data: {"conversation_id": "c_123"}

event: token
data: {"text": "Ahoy "}

event: token
data: {"text": "moussaillon"}

event: done
data: {"text": "Ahoy moussaillon", "usage": {"prompt_tokens": 120, "completion_tokens": 45}}
```

| Event | Payload | Notes |
|---|---|---|
| `meta` | `conversation_id` | Sent once, first |
| `token` | `text` (fragment) | Sent many times. Concatenate to rebuild the reply |
| `done` | `text` (full reply), `usage` | Always the last event on success. The full text is what gets stored in the history |
| `error` | `code`, `message` | Sent instead of `done` if the failure happens after the stream started |

Errors that happen before the stream starts use a normal HTTP error (see Errors).

Frontend note: `EventSource` only supports GET, so the frontend must read this stream with `fetch` and a `ReadableStream`.

### GET /api/conversations/{id}

Response `200`:

```json
{
  "conversation_id": "c_123",
  "messages": [
    { "role": "user", "text": "Hello", "has_image": false },
    { "role": "assistant", "text": "Ahoy!", "has_image": false }
  ]
}
```

The system prompt is never returned. Images are not returned, only the `has_image` flag.
Unknown id: `404 not_found`.

### DELETE /api/conversations/{id}

Response `204` (no body). Unknown id: `404 not_found`.

### POST /api/transcribe

Request (`multipart/form-data`):

- `audio`: file, WAV, max 10 MB.
- `language`: optional, default `fr`.

Response `200`:

```json
{ "text": "Bonjour Jarvis" }
```

The frontend shows this text in the user's bubble, then sends it through `/api/chat`.

### POST /api/speech (reserved)

Not implemented in v0.1. It will return `501 not_implemented` until a TTS provider is chosen.

## Errors

All HTTP errors use the same body:

```json
{ "error": { "code": "rate_limited", "message": "Human-readable message in English." } }
```

| HTTP | `code` | When |
|---|---|---|
| 400 | `invalid_request` | Missing or malformed field, empty text, unsupported image type |
| 404 | `not_found` | Unknown `conversation_id` |
| 413 | `payload_too_large` | Image or audio over the limit |
| 429 | `rate_limited` | Provider quota exceeded |
| 501 | `not_implemented` | Reserved routes |
| 502 | `provider_error` | Provider rejected the call (invalid key, no credit left, model access denied, unknown model, bad response) |
| 503 | `provider_unavailable` | Network failure or provider down |
| 504 | `timeout` | Provider did not answer in time |
| 500 | `internal_error` | Unexpected server error. No stack trace in the response |

The same `code` values are used in the SSE `error` event. The frontend maps each code to a clear message and never shows raw traces.

## Limits (v0.1)

- Text: 4000 characters per message.
- Image: 4 MB (base64), JPEG or PNG. Larger images must be resized by the frontend before sending.
- Audio: 10 MB, WAV.
- History: only the last image is kept in the context sent to the model (cost control).

## Out of scope for v0.1

Authentication, persistence of conversations, TTS, tool calling and agents (part 2).

---

# Balance sheet analysis API (React screen)

Version: 1.0. Implemented in `backend/api.py` (routes, JSON) and `backend/api_session.py`
(the one analysis kept in memory), tested in `jarvis_tests/test_api.py` and
`jarvis_tests/test_api_security.py`. It reuses `run_analysis`, `approve` / `reject`,
`build_report_markdown`, `dumps_analysis` / `loads_analysis` and the functions of
`backend/analysis_view.py`: no business logic of its own. The Streamlit screen
(`backend/app.py`) stays available as a fallback.

## Rules

- Listens on `127.0.0.1:8000` only (`python backend/api.py`). The Vite dev server
  proxies `/api` to `http://127.0.0.1:8000`.
- `Host` must be `127.0.0.1` or `localhost` (any port), else `400` with a plain-text body
  (Starlette `TrustedHostMiddleware`, DNS rebinding).
- A request with an `Origin` header other than `http://127.0.0.1:5173` or
  `http://localhost:5173` gets `403 origin_refused`. CORS allows only these two origins.
- Every `POST` needs the header `X-Jarvis: 1`, else `403 missing_header`
  (it forces a CORS preflight, which another site cannot pass).
- Every response has `X-Content-Type-Options: nosniff` and `Cache-Control: no-store`.
- One analysis at a time. While it runs, any `POST` that changes the state gets
  `409 analysis_running`. No automatic retry of an analysis, ever.
- One chat question at a time. While it runs, starting or loading an analysis, approving,
  rejecting, asking again and « Nouvelle conversation » get `409 chat_busy`.
- The key of the active provider (`TOGETHER_API_KEY` by default, `GROQ_KEY` with the
  alternative provider `LLM_PROVIDER=groq`) stays in the backend `.env`; it is read when the
  first analysis starts or when the first chat question is asked (the chat has its own
  provider, `chat` role). A missing key gives `503 setup_error`.
- Text from the model, the PDF or a saved file is returned as plain JSON strings.
  The frontend shows it as text only (no HTML, no Markdown link or image).
- Errors use the body of the first part: `{"error": {"code": "...", "message": "..."}}`,
  with a French message that can be shown as is. Never a stack trace.

## Routes

| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| GET | `/api/health` | | `200 {"status": "ok"}` | |
| GET | `/api/analysis` | | `200 View` | |
| POST | `/api/analysis` | raw PDF, `Content-Type: application/pdf`, `X-Jarvis-Filename` | `202 View` | `400 invalid_request`, `400 document_refuse`, `413 payload_too_large`, `415 unsupported_media_type`, `409 analysis_running`, `409 chat_busy`, `503 setup_error` |
| POST | `/api/analysis/example` | | `200 View` (saved mode, no model call; not used by the React screen) | `409 analysis_running`, `409 chat_busy`, `500 internal_error` (example file missing or unreadable) |
| POST | `/api/analysis/saved` | saved JSON, `Content-Type: application/json`, 2 MB max | `200 View` (saved mode, no model call) | `400 invalid_saved`, `413`, `415`, `409 analysis_running`, `409 chat_busy` |
| GET | `/api/analysis/saved-file` | | `200` attachment `analyse_jarvis.json` | `409 nothing_to_save` (no result, error or incomplete) |
| POST | `/api/analysis/pending/{index}/approve` | | `200 View` | `409 not_pending`, `409 no_analysis`, `409 analysis_running`, `409 chat_busy`, `500 decision_failed` |
| POST | `/api/analysis/pending/{index}/reject` | | `200 View` | same as approve |
| GET | `/api/analysis/report` | | `200` attachment `rapport_jarvis.md` (`text/markdown`) | `403 approval_required` |
| GET | `/api/analysis/chat` | | `200 ChatState` | |
| POST | `/api/analysis/chat` | `{"question": "..."}`, `Content-Type: application/json`, 8 KB max | `200 ChatReply` | see « Chat » below |
| POST | `/api/analysis/chat/reset` | | `200 {"messages": []}` | `409 chat_busy` |

Errors any route can return:

| HTTP | `code` | When |
|---|---|---|
| 400 | (plain text) | `Host` is not `127.0.0.1` or `localhost` |
| 403 | `origin_refused` | `Origin` header other than the local screen |
| 403 | `missing_header` | `POST` without `X-Jarvis: 1` |
| 400 | `invalid_request` | Path or body validation failed (e.g. a non-integer `{index}`) |
| 404 | `not_found` | Unknown address |
| 405 | `method_not_allowed` | Known address, wrong method |
| 500 | `internal_error` | Unexpected server error, no stack trace |

- `X-Jarvis-Filename`: the file name encoded with `encodeURIComponent` (UTF-8,
  e.g. `bilan%20soci%C3%A9t%C3%A9%202025.pdf`). The server decodes it and cleans it
  (`safe_name`: no tag, no slash, no line break, 80 characters max). Missing or not
  valid UTF-8: `400 invalid_request`.
- The PDF is read from the raw body into memory (never multipart, never written to
  disk), 5 MB and 20 pages max, checked with `check_upload` before any model call.
- A new analysis clears the previous result, its decisions and the chat conversation.
  A refused file leaves the current state unchanged.
- The text extracted from the last uploaded PDF stays in the API memory (never on disk)
  until the next analysis, a loaded analysis or the API stops, so the chat can read it
  again. A saved analysis or the example has no document text.
- The React screen offers « Charger une analyse » (`POST /api/analysis/saved`) and
  « Enregistrer l'analyse » (`GET /api/analysis/saved-file`); it has no button for
  `POST /api/analysis/example` any more (the Streamlit screen still has its own example button).
- The report exists only once the `exporter_rapport` action is approved, whatever
  the client does. A loaded saved analysis always has its actions back « en attente »
  (`agents/saved_analysis.py`): a human must approve again.

## View

```json
{
  "status": "vide | en_cours | terminee",
  "elapsed_s": 72.4,
  "document": {"name": "bilan société 2025.pdf"},
  "progress": [{"agent": "orchestrateur", "call_number": 1, "tools": ["agent_bilan"]},
               {"agent": "bilan", "call_number": 2}],
  "result": null
}
```

`progress` lists the model calls as they happen (agent recognised by its system
prompt, `non identifié` otherwise). `tools` is added to an entry once the model has
answered: the names of the tools it asked for, kept only if they were offered to that
call, in the order asked (`[]` when it asked for none). It is **absent while the call
runs**, and stays absent if the call failed. An orchestrator entry with `agent_<name>`
means that specialist is about to run. Read only: it changes nothing in the analysis.
The detailed steps (arguments, events, durations) are only in `result.trace`, at the end.
The screen builds its « analyse en cours » sentence from `agent` and `tools` only.
The frontend polls `GET /api/analysis` every second while `status` is `en_cours`.
Tested in `jarvis_tests/test_progress_tools.py`.

`result` (null while running or before any analysis):

Example (values shortened; field names and types are those of `backend/api.py`):

```json
{
  "saved": false,
  "saved_notice": null,
  "error": null,
  "incomplete": false,
  "fictitious_agents": ["interne"],
  "fictitious_notice": "Données FICTIVES (démo) : les constats des agents interne ne portent pas sur …",
  "answer": "## Ce qui va bien\n…\n## Quoi faire\n…\n\n## Limites\n\nCode NAF proposé par l'agent Benchmark …\n\nDonnées fictives : les constats des agents interne …",
  "groups": [
    {"type": "bon", "title": "Bon", "findings": [
      {"texte": "…", "source": "bilan.pdf, partie 1/1, compte de résultat",
       "source_affichee": "bilan.pdf, partie 1/1, compte de résultat", "chiffre": "19,05 %",
       "formule": "(5000000-4200000)/4200000*100", "agent": "bilan", "fictive": false}
    ]},
    {"type": "mauvais", "title": "Mauvais", "findings": [
      {"texte": "…", "source": "DONNÉES FICTIVES (démo, pas l'entreprise analysée) — crm_clients.csv",
       "source_affichee": "crm_clients.csv", "chiffre": null, "formule": null,
       "agent": "interne", "fictive": true}
    ]},
    {"type": "action", "title": "À faire", "findings": []}
  ],
  "pending": [{"index": 0, "agent": "synthese", "tool": "exporter_rapport",
               "arguments": "{\"format\": \"markdown\"}", "status": "en attente"}],
  "report_available": false,
  "can_save": true,
  "trace": [{"number": 1, "agent": "bilan", "event": "ok", "tool": "lire_document",
             "arguments": "{\"nom\": \"bilan.pdf\", \"partie\": 1}", "duration_ms": 1}],
  "trace_problems": [],
  "llm_calls": 21,
  "total_tokens": 82000,
  "documents": [{"name": "bilan.pdf", "pages": 2}]
}
```

- `answer` ends with the `## Limites` section written by the code (`agents/limits.py`),
  absent when nothing applies or after an error.
- `trace` and `trace_problems` are always returned; the React screen shows them only with
  `?debug=1` in its address (« Détails techniques »).

- `groups` is always the three groups, in this order. `texte` and `source` are never cut.
- `fictive` marks a finding of an agent on demo data. `source` keeps the full
  `DONNÉES FICTIVES …` prefix; `source_affichee` is the same source without it, for a
  screen that shows a badge instead. The report keeps the prefix.
- `error.code` is an `ErrorCode` value (`RATE_LIMIT`, `AUTH_INVALID`, `REQUEST_TOO_LARGE`,
  `PROVIDER_TIMEOUT`, `PROVIDER_UNAVAILABLE`, `UNKNOWN`; Together: `CREDIT_EXHAUSTED` for
  HTTP 402, `MODEL_ACCESS_DENIED` for HTTP 403, `MODEL_NOT_FOUND` for HTTP 404) or
  `DOCUMENT_REFUSE`, and `error.message` the readable message of the active provider (quota
  message for `RATE_LIMIT`: high demand on Together, tokens per minute on Groq). The React
  screen shows its own text per code (`frontend/src/errors.ts`) and, for `RATE_LIMIT`,
  `CREDIT_EXHAUSTED`, `MODEL_ACCESS_DENIED`, `MODEL_NOT_FOUND` and `AUTH_INVALID`, offers
  « Ouvrir une analyse enregistrée ».
- `saved_notice`: the « Analyse enregistrée le … » line, shown as a banner; `answer`
  never contains it.
- `pending[].arguments` and `trace[].arguments` are JSON text cut at 300 characters.
- `pending[].status`: `en attente`, `approuvée`, `rejetée`. `trace[].event`: `ok`,
  `erreur`, `bloqué`, `en attente`, `approuvée`, `rejetée`.

## Chat about the finished analysis

Implemented in `backend/agents/chat.py` (assistant), `backend/api.py` (routes) and
`backend/api_session.py` (memory, one question at a time). Tested in
`jarvis_tests/test_chat.py` and `jarvis_tests/test_api_chat.py`. Text only, no streaming.

### ChatState (`GET /api/analysis/chat`)

```json
{
  "available": true,
  "reason": null,
  "busy": false,
  "document_readable": true,
  "max_chars": 1000,
  "messages": [
    {"role": "user", "text": "Quel est le point faible principal ?"},
    {"role": "assistant", "text": "… (bilan.pdf, partie 1/1)", "tools": ["lire_document"]}
  ]
}
```

- `available`: `false` while an analysis runs, before any analysis, or when the analysis
  stopped on an error (`result.error`); `reason` is then a French sentence to show. An
  incomplete analysis can be discussed: the assistant is told it is incomplete.
- `busy`: a question is running. The screen locks launching, loading and validating.
- `document_readable`: `true` only after an analysis run by this API (its PDF text is
  kept). `false` for a saved analysis or the example: `lire_document` is then not offered.
- `messages`: the last 10 exchanges, oldest first. `tools` lists the tools that succeeded.

### Ask (`POST /api/analysis/chat`)

Request: `{"question": "..."}`, 1 to 1 000 characters once trimmed, no control character
except line break and tab. Response `200`:

```json
{
  "answer": {"role": "assistant", "text": "…", "tools": ["calculer"]},
  "messages": [ … ],
  "llm_calls": 2,
  "total_tokens": 6100
}
```

| HTTP | `code` | When |
|---|---|---|
| 400 | `invalid_request` | Not JSON, no `question`, not a text, empty, over 1 000 characters, control character |
| 413 | `payload_too_large` | Body over 8 KB |
| 415 | `unsupported_media_type` | `Content-Type` is not `application/json` |
| 409 | `analysis_running` | An analysis is running |
| 409 | `no_analysis` | No analysis to discuss |
| 409 | `analysis_failed` | The analysis stopped on an error |
| 409 | `chat_busy` | A question is already running |
| 429 | `rate_limited` | Provider limit still reached after the retries (Together: high demand; Groq: quota per minute); the question is not resent |
| 502 | `provider_error` | Key refused, no credit left (Together 402), model access denied (Together 403), unknown model (Together 404), or the provider rejected the call |
| 503 | `setup_error` | The chat model cannot be built (`.env`, missing key) |
| 503 | `provider_unavailable` | Network failure or provider down |
| 504 | `timeout` | The provider did not answer in time |
| 500 | `internal_error` | Unexpected server error, no stack trace |

A failed question is not stored: the screen keeps it in the input field.

### Limits and guarantees

| Item | Value |
|---|---|
| Tools | `lire_document` (only when `document_readable`), `calculer`, `rechercher_rag`. Nothing else is registered: no tool records a finding, approves, rejects or exports |
| Model calls per question | 3 at most (then a fixed message) |
| Tool result sent to the model | 2 500 characters at most, with a visible « résultat tronqué » notice |
| Memory sent to the model | last 3 exchanges, each answer cut to 800 characters |
| Answer | `max_tokens` of the `chat` role on Together (2 048 by default, `LLM_MAX_TOKENS_CHAT`), 1 024 on Groq; `temperature` 0.2 |
| Provider retries | 2 per model call (own provider, `chat` role). The application never resends a question |

- The analysis (answer, findings with type, text, figure, formula, source, agent and the
  fictitious flag, actions with their status, « rapport disponible », document names) goes
  to the model as data, in its own message, one line per item. The PDF text is never put
  in it: the model reads a part only through `lire_document`.
- When `rechercher_rag` succeeded, the code adds a last line saying that the internal
  extracts are fictitious demo data.
- Neither the question nor the answer is logged (only lengths, tool names, tokens).
