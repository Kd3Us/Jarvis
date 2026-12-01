# Jarvis API Contract

> **Not implemented.** This first part (chat, conversations, transcription, speech) is a
> v0.1 draft: `backend/api.py` implements none of these routes except `GET /api/health`.
> The implemented API is the second part, « Balance sheet analysis API (React screen) ».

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
| 502 | `provider_error` | Provider rejected the call (invalid key, bad response) |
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
- `Host` must be `127.0.0.1` or `localhost` (any port), else `400` (DNS rebinding).
- A request with an `Origin` header other than `http://127.0.0.1:5173` or
  `http://localhost:5173` gets `403 origin_refused`. CORS allows only these two origins.
- Every `POST` needs the header `X-Jarvis: 1`, else `403 missing_header`
  (it forces a CORS preflight, which another site cannot pass).
- Every response has `X-Content-Type-Options: nosniff` and `Cache-Control: no-store`.
- One analysis at a time. While it runs, any `POST` that changes the state gets
  `409 analysis_running`. No automatic retry, ever.
- The Groq key stays in the backend `.env`; it is read when the first analysis starts.
- Text from the model, the PDF or a saved file is returned as plain JSON strings.
  The frontend shows it as text only (no HTML, no Markdown link or image).
- Errors use the body of the first part: `{"error": {"code": "...", "message": "..."}}`,
  with a French message that can be shown as is. Never a stack trace.

## Routes

| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| GET | `/api/health` | | `200 {"status": "ok"}` | |
| GET | `/api/analysis` | | `200 View` | |
| POST | `/api/analysis` | raw PDF, `Content-Type: application/pdf`, `X-Jarvis-Filename` | `202 View` | `400 invalid_request`, `400 document_refuse`, `413 payload_too_large`, `415 unsupported_media_type`, `409 analysis_running`, `503 setup_error` |
| POST | `/api/analysis/example` | | `200 View` (saved mode, no model call) | `409 analysis_running` |
| POST | `/api/analysis/saved` | saved JSON, `Content-Type: application/json`, 2 MB max | `200 View` (saved mode, no model call) | `400 invalid_saved`, `413`, `415`, `409 analysis_running` |
| GET | `/api/analysis/saved-file` | | `200` attachment `analyse_jarvis.json` | `409 nothing_to_save` (no result, error or incomplete) |
| POST | `/api/analysis/pending/{index}/approve` | | `200 View` | `409 not_pending`, `409 no_analysis`, `409 analysis_running`, `500 decision_failed` |
| POST | `/api/analysis/pending/{index}/reject` | | `200 View` | same as approve |
| GET | `/api/analysis/report` | | `200` attachment `rapport_jarvis.md` (`text/markdown`) | `403 approval_required` |

- `X-Jarvis-Filename`: the file name encoded with `encodeURIComponent` (UTF-8,
  e.g. `bilan%20soci%C3%A9t%C3%A9%202025.pdf`). The server decodes it and cleans it
  (`safe_name`: no tag, no slash, no line break, 80 characters max). Missing or not
  valid UTF-8: `400 invalid_request`.
- The PDF is read from the raw body into memory (never multipart, never written to
  disk), 5 MB and 20 pages max, checked with `check_upload` before any model call.
- A new analysis clears the previous result and its decisions. A refused file
  leaves the current state unchanged.
- The report exists only once the `exporter_rapport` action is approved, whatever
  the client does. A loaded saved analysis always has its actions back « en attente »
  (`agents/saved_analysis.py`): a human must approve again.

## View

```json
{
  "status": "vide | en_cours | terminee",
  "elapsed_s": 72.4,
  "document": {"name": "bilan société 2025.pdf"},
  "progress": [{"agent": "orchestrateur", "call_number": 1}, {"agent": "bilan", "call_number": 2}],
  "result": null
}
```

`progress` lists the model calls as they happen (agent recognised by its system
prompt, `non identifié` otherwise). Tools appear only in `result.trace`, at the end.
The frontend polls `GET /api/analysis` while `status` is `en_cours`.

`result` (null while running or before any analysis):

> The example below dates from the old provisional Bilan agent: today Bilan reads the
> uploaded PDF (`lister_documents`, `lire_document`, `calculer`), its findings are not
> fictitious and its trace has no `lire_poste_bilan` step. The field names and types are
> still those of `backend/api.py`.

```json
{
  "saved": false,
  "saved_notice": null,
  "error": null,
  "incomplete": false,
  "fictitious_agents": ["bilan", "interne"],
  "fictitious_notice": "Données FICTIVES (démo) : les constats des agents bilan, interne ne portent pas sur …",
  "answer": "## Ce qui va bien\n…\nLimites : …",
  "groups": [
    {"type": "bon", "title": "Bon", "findings": [
      {"texte": "…", "source": "DONNÉES FICTIVES (démo, pas l'entreprise analysée) — bilan, trésorerie",
       "source_affichee": "bilan, trésorerie", "chiffre": "85 000 €", "formule": "poste trésorerie",
       "agent": "bilan", "fictive": true}
    ]},
    {"type": "mauvais", "title": "Mauvais", "findings": []},
    {"type": "action", "title": "À faire", "findings": []}
  ],
  "pending": [{"index": 0, "agent": "synthese", "tool": "exporter_rapport",
               "arguments": "{\"format\": \"markdown\"}", "status": "en attente"}],
  "report_available": false,
  "can_save": true,
  "trace": [{"number": 1, "agent": "bilan", "event": "ok", "tool": "lire_poste_bilan",
             "arguments": "{\"poste\": \"tresorerie\"}", "duration_ms": 1}],
  "trace_problems": [],
  "llm_calls": 13,
  "total_tokens": 27500,
  "documents": [{"name": "bilan.pdf", "pages": 2}]
}
```

- `groups` is always the three groups, in this order. `texte` and `source` are never cut.
- `fictive` marks a finding of an agent on demo data. `source` keeps the full
  `DONNÉES FICTIVES …` prefix; `source_affichee` is the same source without it, for a
  screen that shows a badge instead. The report keeps the prefix.
- `error.code` is an `ErrorCode` value (`RATE_LIMIT`, `AUTH_INVALID`, `DOCUMENT_REFUSE`, …)
  and `error.message` the readable message (quota message for `RATE_LIMIT`).
- `saved_notice`: the « Analyse enregistrée le … » line, shown as a banner; `answer`
  never contains it.
- `pending[].arguments` and `trace[].arguments` are JSON text cut at 300 characters.
- `pending[].status`: `en attente`, `approuvée`, `rejetée`. `trace[].event`: `ok`,
  `erreur`, `bloqué`, `en attente`, `approuvée`, `rejetée`.
