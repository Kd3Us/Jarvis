# Echo API Contract

> **Not implemented.** This first part (chat, conversations, transcription, speech) is a
> v0.1 draft: `backend/api.py` implements none of these routes except `GET /api/health`.
> The implemented API is the second part, « Balance sheet analysis API (React screen) ».
> The text chat about an analysis that is implemented is not this draft: see « Chat about
> the finished analysis » (`/api/analysis/chat`, streamed on request since UX-08, no image).
> The last part, « Analysis contract v2 (CTR-02) », is **served on request** since INT-01: the routes
> that return the analysis take `?contract=2` (the React screen does). v1 stays the default.
> The voice routes of this draft (`/api/transcribe`, `/api/speech`) are **superseded** by
> « Voice API (CTR-04) » (`/api/voice/transcribe`, `/api/voice/speak`), implemented with Together, or with stubs when `VOICE_STUB=1`.
> Its image is **superseded** by « Question about an image (REV-02) » (`/api/analysis/chat/image`), same format and limit.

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
| POST | `/api/transcribe` | Speech-to-text. **Superseded** by `POST /api/voice/transcribe` (CTR-04) |
| POST | `/api/speech` | Text-to-speech. **Superseded** by `POST /api/voice/speak` (CTR-04) |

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
{ "text": "Bonjour Echo" }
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
- Every `POST` needs the header `X-Echo: 1`, else `403 missing_header`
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
| GET | `/api/naf-2025` | `?code=46.39Y` | `200 Conversion` (BEN-06), see « Company » below | `400 invalid_naf`, `404 naf_not_found` |
| GET | `/api/analysis` | | `200 View` | |
| POST | `/api/analysis` | raw PDF, `Content-Type: application/pdf`, `X-Echo-Filename`; optional `X-Echo-Siren`, `X-Echo-Naf` (BEN-01) | `202 View` | `400 invalid_request`, `400 invalid_identifier`, `400 invalid_naf`, `400 document_refuse` (empty, unreadable, over 20 pages, or a scan, even with a text in it: D58), `413 payload_too_large`, `415 unsupported_media_type`, `409 analysis_running`, `409 chat_busy`, `503 setup_error` |
| POST | `/api/analysis/example` | | `200 View` (saved mode, no model call; not used by the React screen) | `409 analysis_running`, `409 chat_busy`, `500 internal_error` (example file missing or unreadable) |
| POST | `/api/analysis/saved` | saved JSON, `Content-Type: application/json`, 2 MB max | `200 View` (saved mode, no model call) | `400 invalid_saved`, `413`, `415`, `409 analysis_running`, `409 chat_busy` |
| POST | `/api/analysis/document` | `{"document": "bilan.pdf", "page": 1, "label": "Créances clients", "value": 1588800}`, `Content-Type: application/json`, 4 KB max | `200` the PDF (UX-04) | see « Page of a figure » below |
| GET | `/api/analysis/saved-file` | | `200` attachment `analyse_echo.json` | `409 nothing_to_save` (no result, error or incomplete) |
| POST | `/api/analysis/pending/{index}/approve` | | `200 View` | `409 not_pending`, `409 no_analysis`, `409 analysis_running`, `409 chat_busy`, `500 decision_failed` |
| POST | `/api/analysis/pending/{index}/reject` | | `200 View` | same as approve |
| GET | `/api/analysis/report` | | `200` attachment `rapport_echo.md` (`text/markdown`) | `403 approval_required` |
| GET | `/api/project/export` | | `200` attachment `projet_echo.json` (UX-05) | see « Project file » below |
| POST | `/api/project/import` | project JSON, `Content-Type: application/json`, 2 MB max | `200 View` (saved mode, no model call) | see « Project file » below |
| GET | `/api/analysis/chat` | | `200 ChatState` | |
| POST | `/api/analysis/chat/image` | `{"question": "...", "image": "data:image/jpeg;base64,..."}`, `Content-Type: application/json`, 4 MB max | `200 ChatReply` | see « Question about an image (REV-02) » |
| POST | `/api/analysis/chat` | `{"question": "..."}`, `Content-Type: application/json`, 8 KB max | `200 ChatReply` | see « Chat » below |
| POST | `/api/simulate` | `{"selling_price_pct": 3}`, `Content-Type: application/json`, 1 KB max | `200 SimulationResult` (UX-09) | see « Simulation » below |
| POST | `/api/analysis/chat/reset` | | `200 {"messages": []}` | `409 chat_busy` |
| GET | `/api/privacy` | | `200 {"retention_hours", "text_provider", "voice_provider"}` (QUA-05) | |
| POST | `/api/company` | `{"id": "<SIREN or SIRET>"}`, `Content-Type: application/json`, 1 KB max | `200 {"company": CompanyProfile}` (BEN-01) | `400 invalid_identifier`, `404 company_not_found`, `503 company_lookup_unavailable` |
| GET | `/api/naf` | `?code=46.39B` | `200` label and close activities (BEN-02), see « Activity » below | `400 invalid_naf`, `404 naf_not_found` |

Errors any route can return:

| HTTP | `code` | When |
|---|---|---|
| 400 | (plain text) | `Host` is not `127.0.0.1` or `localhost` |
| 403 | `origin_refused` | `Origin` header other than the local screen |
| 403 | `missing_header` | `POST` without `X-Echo: 1` |
| 400 | `invalid_request` | Path, query or body validation failed (e.g. a non-integer `{index}`, an unknown `contract`) |
| 404 | `not_found` | Unknown address |
| 405 | `method_not_allowed` | Known address, wrong method |
| 500 | `internal_error` | Unexpected server error, no stack trace |

- `?contract=1` or `?contract=2` (INT-01, DECISIONS.md D36), on every route that returns a `View`
  (`GET` and `POST /api/analysis`, `/example`, `/saved`, `/pending/{index}/approve` and `/reject`,
  `/api/project/import`): the format of `result`. `1`, the default, is the v1 `result` described in « View » below; `2` asks for the
  CTR-02 format (last part of this document). Any other value: `400 invalid_request`. A request for `2`
  gets **v1** in the two cases where v2 would say less: no finding has a value computed by the code (no
  usable balance sheet, the example, an analysis saved before DAT-09), or a sentence of « Limites » has
  no CTR-02 code (an edited saved file). The reader tells them apart with `contract_version`: `"2.0.0"`
  in v2, absent in v1. The React screen always asks for `2` and reads both.
- `X-Echo-Filename`: the file name encoded with `encodeURIComponent` (UTF-8,
  e.g. `bilan%20soci%C3%A9t%C3%A9%202025.pdf`). The server decodes it and cleans it
  (`safe_name`: no tag, no slash, no line break, 80 characters max). Missing or not
  valid UTF-8: `400 invalid_request`.
- The PDF is read from the raw body into memory (never multipart, never written to
  disk), 5 MB and 20 pages max, checked with `check_upload` before any model call. It stays in memory as long as
  its text (UX-04, [D55](decisions/D55-cited-page.md)).
- Reading of the balance sheet (INT-01, D36): with the real providers, the analysis thread first reads
  the tables of the PDF (`services/balance_sheet_reader.py`: extraction DAT-01, one model call, two at
  most, on the model of the specialists), then gives the normalized balance sheet (CTR-01) to the agents.
  A reading that fails, whatever the reason, never stops the analysis: the agents work from the document
  as before, « Limites » say why, and the route answers as usual. Its calls and tokens are part of
  `llm_calls` and `total_tokens`.
- A new analysis clears the previous result, its decisions and the chat conversation.
  A refused file leaves the current state unchanged.
- The text extracted from the last uploaded PDF stays in the API memory (never on disk)
  until the next analysis, a loaded analysis or the API stops, so the chat can read it
  again. A saved analysis or the example has no document text.
- **Retention (QUA-05, [D46](decisions/D46-retention.md))**: 24 hours at most after a PDF or a saved analysis arrived
  (`ECHO_RETENTION_HOURS`, shorter only), the text, the analysis, the decisions and the chat are deleted. The state is
  then the empty one: `GET /api/analysis` gives `"status": "vide"`, the chat answers `409 no_analysis`, the report
  `403 approval_required`. A question does not extend the delay; an analysis or a question in progress ends first.
- `GET /api/privacy` (QUA-05): what the notice of the upload screen needs. `text_provider` and `voice_provider` are
  `{"name": "Together AI", "policy_url": "https://…"}`; `text_provider` is `null` when `LLM_PROVIDER` is unknown.
- The React screen offers « Enregistrer l'analyse » (`GET /api/project/export`) and « Charger une analyse »
  (`POST /api/project/import`, or `POST /api/analysis/saved` for an older file: it reads `format` first,
  [D70](decisions/D70-project-file-on-screen.md)). It has no button for `GET /api/analysis/saved-file` nor
  `POST /api/analysis/example` any more (the Streamlit screen still has its own example button).
- `X-Echo-Siren` and `X-Echo-Naf` (BEN-01, DECISIONS.md D31), both optional, checked before
  anything starts (no model built, no lookup): a SIREN (9 digits) or a SIRET (14 digits), spaces
  allowed, with a valid Luhn key, else `400 invalid_identifier`; a NAF code `00.00A` (spaces and
  case cleaned), else `400 invalid_naf`. BEN-06: a code of the NAF 2025 is converted (« Company »
  below); `47.24Y>47.81Z` is one with the activity that the user picked among its `equivalents`, and
  a pair that is not in the table of the Insee is refused too. The server chooses the NAF code of the analysis itself,
  in the analysis thread: typed code (no lookup), else the Sirene code of the typed SIREN / SIRET,
  else of the SIREN read in the PDF, else the Benchmark agent proposes one as before. A PDF that
  says « Entreprise fictive » gets no lookup and no Sirene data. A failed lookup never stops the
  analysis. Each case adds its sentence to « Limites » (codes `naf_*`, `siren_mismatch`,
  `fictitious_document`, see `limits` below). The identifier is never logged.
- The report exists only once the `exporter_rapport` action is approved, whatever
  the client does. A loaded saved analysis always has its actions back « en attente »
  (`agents/saved_analysis.py`): a human must approve again.

## Activity (`GET /api/naf?code=46.39B`, BEN-02)

What a NAF rév. 2 code means, and the closest activities, from the nomenclature of the INSEE kept in
[data/sector/naf_rev2.json](../data/sector/README.md): nothing is called. Implemented in
[naf_neighbours.py](../backend/services/naf_neighbours.py), tested in `jarvis_tests/test_naf_neighbours.py`.

```json
{"code": "46.39B", "label": "Commerce de gros (commerce interentreprises) alimentaire non spécialisé",
 "compared_class": "46.39",
 "close": [
   {"code": "46.39A", "label": "Commerce de gros (commerce interentreprises) de produits surgelés", "level": "class",
    "reason": "Même classe 46.39 : Commerce de gros non spécialisé de denrées, boissons et tabac."},
   {"code": "46.38B", "label": "Commerce de gros (commerce interentreprises) alimentaire spécialisé divers", "level": "group",
    "reason": "Même groupe 46.3 : Commerce de gros de produits alimentaires, de boissons et de tabac. Mot commun : alimentaire."}
 ]}
```

- `close`: five at most (two shown here), the closest first, empty when nothing is close. `level`: `class`, `group` or
  `division`.
- `compared_class`: what the Benchmark compares, as a whole: the codes of `level` `class` are part of it.
- Labels and reasons are French texts. Errors: `400 invalid_naf` (format), `404 naf_not_found` (no such code in the NAF rév. 2).

## Company (`POST /api/company`, BEN-01)

Body `{"id": "356 000 000"}` (spaces allowed), with `X-Echo: 1` like every POST. The
identifier travels in the body, never in the URL, so no access log keeps it. Looks a SIREN or a SIRET up in the API Recherche d'entreprises
(`https://recherche-entreprises.api.gouv.fr/search`, `minimal=true`, never the managers), 5 s, one
attempt, cache 24 h in memory (« not found » cached, failures never). No model call.

```json
{"company": {
  "siren": "356000000",
  "code_naf": "53.10Z",
  "nomenclature": "rév. 2",
  "naf_transmis": true,
  "conversion": null,
  "forme_juridique": {"code": "5510", "libelle": "Société anonyme à conseil d'administration"},
  "effectif": {"code": "53", "libelle": "10 000 salariés et plus", "annee": "2024"},
  "region": {"code": "11", "libelle": "Île-de-France"},
  "active": true,
  "consulte_le": "2026-12-27"
}}
```

- Codes and INSEE labels only (legal categories level II, regions of the COG 2026, headcount bands
  `EFF_TR`, copied as written); an unknown code keeps its code with `libelle: null`. Never a name,
  an address nor a manager.
- `nomenclature`: version of `code_naf`, read from the code itself: `rév. 2`, `2025` (Sirene moves to the NAF 2025
  on 5-6 January 2027) or `inconnue`. `naf_transmis`: the comparison has its class without any choice, from a code
  in `rév. 2` or converted to a single class. The screen prefills « Code NAF » with a code in `rév. 2` only.
- `conversion` (BEN-06, [D63](decisions/D63-naf-2025.md)): `null` unless the code is of the NAF 2025. `equivalents`: its codes in NAF rév. 2,
  in the order of the table of the Insee, empty when it gives none. `compared_class`: their class when there is only one, else `null`:
  the user picks an activity (sent as `47.24Y>47.81Z` in `X-Echo-Naf`), or the Benchmark agent chooses among them. Same object for a typed code with `GET /api/naf-2025`; a code
  of the NAF rév. 2 has nothing to convert (404). Labels are French.

  ```json
  {"code": "46.39Y", "label": "Commerce de gros non spécialisé de denrées, boissons et tabac",
   "equivalents": [{"code": "46.39A", "label": "Commerce de gros (commerce interentreprises) de produits surgelés"},
                   {"code": "46.39B", "label": "Commerce de gros (commerce interentreprises) alimentaire non spécialisé"}],
   "compared_class": "46.39"}
  ```
- `code_naf`: `null` when the API gives a code of another format.
- `active`: false when Sirene says the company ceased.
- Errors: `400 invalid_identifier` (format or key, `id` missing, not a string or body unreadable; no
  call), `415 unsupported_media_type` (not JSON), `413 payload_too_large` (over 1 KB), `404 company_not_found` (« Entreprise
  introuvable ou non diffusible dans le répertoire Sirene. »), `503 company_lookup_unavailable`
  (service down, timeout, HTTP 429 or unreadable answer). Every 404 / 503 message ends with
  « Saisissez le code NAF à la main (format 00.00A). ».

## Page of a figure (`POST /api/analysis/document`, UX-04)

The PDF of the analysis, to open at the page a figure comes from. Implemented in
[cited_page.py](../backend/services/cited_page.py), tested in `jarvis_tests/test_cited_page.py`.

- Body: `document`, `page` and `label` of a `balance_sheet` source of the report; `value`, optional: the amount as printed
  (`value` of the input). `document` is optional: with it, the PDF of another analysis is never given (two tabs).
- `200`, `application/pdf`: a copy with the line highlighted, or the PDF as it was uploaded when the line is not found, when
  the PDF is protected, or when its compressed objects unpack to more than 5 MB.

| Response header | Meaning |
|---|---|
| `X-Echo-Highlight` | `value`: the line and its amount. `line`: the line only (no `value` in the request, or the amount is not found, or is there twice, or its place is not known). `none`: the line is not found on this page, or is there twice: never a guess |
| `X-Echo-View` | what to write after `#` in the address of the PDF, so that the viewer of the browser opens at the line |

| HTTP | `code` | When |
|---|---|---|
| 400 | `invalid_request` | not JSON, `page` not a page of the PDF, `label` empty or over 500 characters, `value` not a number |
| 409 | `document_unavailable` | the API has no PDF, or another one than `document`: loaded analysis, PDF deleted, new analysis. The message gives the page to open |
| 409 | `analysis_running` | an analysis is running |
| 413, 415 | `payload_too_large`, `unsupported_media_type` | |

It is a `POST` so that no log of addresses keeps a line of the balance sheet, and so that `X-Echo: 1` is required.

`document.viewable` in the View says whether the API still has the PDF, so whether this route can answer.

## View

```json
{
  "status": "vide | en_cours | terminee",
  "elapsed_s": 72.4,
  "document": {"name": "bilan société 2025.pdf", "viewable": true},
  "progress": [{"agent": "extraction", "call_number": 1, "tools": []},
               {"agent": "orchestrateur", "call_number": 2, "tools": ["agent_bilan"]},
               {"agent": "bilan", "call_number": 3}],
  "result": null,
  "expires_at": "2026-12-29T10:15:00+00:00"
}
```

`expires_at` (QUA-05): when everything is deleted, ISO 8601 in UTC; `null` when there is nothing to delete. The screen warns
one hour before (UX-06).

`progress` lists the model calls as they happen (agent recognised by its system
prompt, `non identifié` otherwise). Since INT-01 the first entry is `extraction`, the reading of the
balance sheet of the PDF before any agent (`tools` is then `[]`); there is none when the PDF has no table
to read. `tools` is added to an entry once the model has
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
       "formule": "(5000000-4200000)/4200000*100", "agent": "bilan", "fictive": false,
       "indicator_id": "growth.revenue_yoy_pct"}
    ]},
    {"type": "mauvais", "title": "Mauvais", "findings": [
      {"texte": "…", "source": "DONNÉES FICTIVES (démo, pas l'entreprise analysée) — crm_clients.csv",
       "source_affichee": "crm_clients.csv", "chiffre": null, "formule": null,
       "agent": "interne", "fictive": true, "indicator_id": null}
    ]},
    {"type": "action", "title": "À faire", "findings": []}
  ],
  "pending": [{"index": 0, "agent": "synthese", "tool": "exporter_rapport",
               "arguments": "{\"format\": \"markdown\"}", "status": "en attente"}],
  "report_available": false,
  "can_save": true,
  "trace": [{"number": 1, "agent": "bilan", "event": "ok", "tool": "lire_document",
             "arguments": "{\"nom\": \"masqué (9 caractères)\", \"partie\": 1}", "duration_ms": 1,
             "attempt": 1, "error_code": null}],
  "trace_problems": [],
  "llm_calls": 21,
  "total_tokens": 82000,
  "documents": [{"name": "bilan.pdf", "pages": 2}]
}
```

- `answer` ends with the `## Limites` section written by the code (`agents/limits.py`),
  absent when nothing applies or after an error.
- When the balance sheet of the PDF could not be used (INT-01), « Limites » say it in one sentence, with
  the cause: « Tableaux du bilan non exploités (aucun tableau de montants reconnu) : les indicateurs ne
  sont pas calculés par le code, les chiffres viennent de la lecture du document par l'agent Bilan. »
- With the normalized balance sheet read from the PDF (DAT-07, given by the API since INT-01),
  « Limites » can also say, before the Benchmark sentences: the balance sheet does not
  follow CTR-01 and was not used; « Incohérence du bilan : … » (the `error` anomalies
  of `extraction/validation.py`, at most 5, then « Et N autres incohérences … »); « Point à
  vérifier dans le bilan : … » (net income mismatch, a warning); one sentence per
  indicator the code could not compute (« Marge nette (N) non calculable : … »), or a single one
  when the unit of the amounts is not read. The JSON format is unchanged: these are sentences of
  `answer`. The same facts are also kept as CTR-02 limits in `AnalysisResult.limits` (DAT-09:
  `balance_sheet_inconsistent` for each `error` inconsistency, without the cap of 5, then
  `indicator_not_computable`), served in the `limits` of v2. The text of a limit cites no internal
  identifier (UX-10, D35): a balance sheet line has its everyday French name (« résultat net » (N)),
  its CTR-01 path stays in `fields`.
- With a normalized balance sheet, the Bilan findings keep the v1 fields: `chiffre` (« 79,06
  jours »), `formule` (numeric formula in currency units) and `source` (document, year, labels
  and pages) are written by the code from the indicator library, never by the model. An action
  that quotes numbers gets, since DAT-08, the `source` of the balance sheet lines behind the numbers
  the code found (« bilan.pdf, bilan normalisé : Achats consommés de marchandises (N, p. 2) »),
  never a number it did not find (« bilan.pdf, bilan normalisé » alone); an action without number
  keeps the `source` of its indicator. In the saved analysis file, the `findings` entries keep only
  these v1 fields; the CTR-02 fields are in its `ctr02` block (see « Analysis (`result`) » in CTR-02).
- Readable texts (INT-01, `backend/agents/readable_text.py`): the code writes the numbers of `texte`,
  `answer` and `chiffre` the French way (« 0,9 % », « 809 900 € », « contre » and not « vs », no « ratio »
  after a decimal number) and takes the names of technical files (`.md`, `.csv`, `.json`) out of the
  sentences. `source` still names the file. A text the code is not sure to read (dates, codes, formulas,
  « 1.083 ») stays as written. Only the writing changes, never a value.
- Who writes what, for an analysis started by this API (INT-01, `backend/agents/finding_rules.py`): only the
  Synthèse records « action » findings; six indicators (growth, gross, operating and net margin, current
  ratio, receivables in days) and the comparable margins get a finding written by the code when the
  model left them out; a margin under the median of the sector is « mauvais », « bon » from the median up.
  A Bilan finding with the wrong type, or that writes « hausse de 5 points » for a fall of 5 points, is
  replaced by the one of the code (DAT-14, [D72](decisions/D72-side-from-the-code.md)).
- `trace` and `trace_problems` are always returned; the React screen shows them only with
  `?debug=1` in its address (« Détails techniques »).

- `groups` is always the three groups, in this order. `texte` and `source` are never cut.
- `indicator_id` (UX-10, optional, added after the seven fields above, which do not change): the id of
  the DAT-04 indicator the finding is about (an action: the one it targets), or `null` when the
  finding is about no indicator (Benchmark, internal data, free formula). An older API or saved file
  may not send it: the screen then reads `null`. The React screen uses it only to show the plain
  label, explanation and detail of its dictionary (`frontend/src/i18n/indicators.ts`).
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
  `pending[].arguments` are the raw arguments (the action runs with them once approved).
- Execution journal (QUA-01, `backend/agents/journal.py`): `trace[].arguments` is a summary, never
  the raw arguments, also in the saved file and in Streamlit. Allowlist per tool: values of a closed
  list (`table`, `indicator_id`, `period`, `format`), bounded integers (`partie`, `nombre`), the NAF
  code; free text as « masqué (N caractères) » (`mission`, `formule`, `requete`, `client`, `cle`,
  `titre`, `nom`), « masqué » for another value (`chiffre_affaires_euros`), « N éléments » for
  `colonnes`; `constats` as `{"nombre", "types", "indicateurs"}`, never their text, source, figure
  or formula. A tool absent from the table shows no argument; an argument absent from the table only
  counts in `arguments_non_prevus`. A tool unknown to the registry is written `inconnu` (also in the
  logs). An analysis saved before QUA-01 is summarized again at load, and its failed steps on a tool
  absent from the table are written `inconnu`.
- `trace[].attempt` (integer ≥ 1): rank of the call of this tool by this agent since its last
  success. A decision (`approuvée`, `rejetée`, or an `erreur` after approval) has the attempt of its
  `en attente` step; after `approuvée` or `rejetée` the next call starts again at 1.
- `trace[].error_code`: `null` without error, else `TOOL_UNKNOWN`, `ARGUMENTS_UNREADABLE`,
  `ARGUMENTS_INVALID`, `FINAL_MODE_BLOCKED`, `CALL_LIMIT`, `REPEATED_CALL`, `TOOL_EXCEPTION`, the
  `ErrorCode` of a specialist whose provider failed (`RATE_LIMIT`, `PROVIDER_TIMEOUT`, …), or
  `NOT_RECORDED` for an `erreur` / `bloqué` step of an analysis saved before QUA-01. Never the
  exception message. Tested in `jarvis_tests/test_execution_journal.py`.
- `pending[].status`: `en attente`, `approuvée`, `rejetée`. `trace[].event`: `ok`,
  `erreur`, `bloqué`, `en attente`, `approuvée`, `rejetée`.

## Simulation (`POST /api/simulate`, UX-09)

« What would my margins be with other prices, quantities or costs? » Implemented in
[simulation.py](../backend/services/simulation.py), tested in `jarvis_tests/test_simulation.py`. **No model is called**,
nothing is kept: the balance sheet, the analysis, the saved file and the report do not change.

Body: the change of each lever in percent, from -50 to 50; 0 when it is not given.

| Lever | What moves |
|---|---|
| `selling_price_pct` | the sales, for the same quantities |
| `volume_pct` | the sales and the cost of the goods |
| `purchase_cost_pct` | the cost of the goods, for the same quantities |
| `other_costs_pct` | the external charges and the staff costs; they do not follow the quantities |

```json
{
  "simulated": true,
  "levers": {"selling_price_pct": 3.0, "volume_pct": 0.0, "purchase_cost_pct": 0.0, "other_costs_pct": 0.0},
  "unavailable_levers": [],
  "currency": "EUR",
  "amounts": [{"id": "revenue", "real": 7200000.0, "simulated": 7416000.0}],
  "indicators": [
    {"indicator_id": "profitability.gross_margin_pct",
     "real": {"number": 20.0, "unit": "percent"}, "simulated": {"number": 22.33, "unit": "percent"}}
  ]
}
```

- `amounts`, on the last financial year, multiplied by the unit of the balance sheet: `revenue`, `cost_of_goods_sold`,
  `gross_profit`, and when their lines are known `other_costs` and `operating_income`. `currency`: `null` when the
  balance sheet does not give it.
- `indicators`: gross margin, and operating margin when the operating income is known. Computed by the library of the
  report (DAT-04): `real` is the figure of the report. The net margin is not simulated: the tax would change too.
- `unavailable_levers`: the levers that this balance sheet does not allow.

| HTTP | `code` | When |
|---|---|---|
| 400 | `invalid_request` | not JSON, unknown lever, not a number, over 50 % |
| 409 | `simulation_unavailable` | not all the lines: an older saved analysis does not contain them (a project does), or they could not be read, or the sales or the goods are missing or inconsistent. The message gives the reason, in French |
| 409 | `no_analysis`, `analysis_running` | nothing to simulate yet |
| 413, 415 | `payload_too_large`, `unsupported_media_type` | |

## Chat about the finished analysis

Implemented in `backend/agents/chat.py` (assistant), `backend/api.py` (routes) and
`backend/api_session.py` (memory, one question at a time). Tested in
`jarvis_tests/test_chat.py` and `jarvis_tests/test_api_chat.py`. Text only; streamed on request (UX-08).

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
- `"restored": true` (UX-05) on a message that comes from a project file, absent on the others. These messages are shown
  only: the model does not know them, and the screen says so (UX-06).

### Ask (`POST /api/analysis/chat`)

Request: `{"question": "...", "spoken": false}` (`spoken` optional, CTR-04), the question 1 to 1 000 characters once trimmed, no control character
except line break and tab. Response `200`:

```json
{
  "answer": {"role": "assistant", "text": "…", "tools": ["calculer"]},
  "messages": [ … ],
  "llm_calls": 2,
  "total_tokens": 6100,
  "spoken": false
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

### Streamed answer (UX-08)

The same `POST /api/analysis/chat` with `Accept: text/event-stream` answers with server-sent events (`event:` and
`data:` lines, the data in JSON). Implemented in `backend/chat_events.py`, `backend/agents/chat_stream.py` and the
`complete_live` method of the providers. Tested in `jarvis_tests/test_chat_stream.py`.

| Event | Data | Meaning |
|---|---|---|
| `delta` | `{"text": "La marge "}` | A piece of the answer, to add to the previous ones |
| `restart` | `{"tools": ["calculer"]}` | Forget the pieces: they were not the answer. The model uses these tools. `[]`: its call starts again, or it asked for a tool that does not exist |
| `done` | the `200` body above, plus `first_text_ms` (or `null`) and `total_ms` | The answer as it is stored. Always the last event of an answered question |
| `error` | `{"code": "timeout", "message": "…"}` | Failure after the first event, with the codes above. Always the last event; nothing is stored |

- **A failure before the first event is a normal HTTP error**, with the codes above: the response only starts with
  the first event.
- The pieces are a preview. **The text of `done` replaces them**, and can differ: the code removes the spaces around it,
  adds the sentence on fictitious data or the one that says the answer was cut, and gives a fixed sentence instead when
  the model gave no answer (3 calls used, or an empty text). The reasoning of the model is never sent.
- **A dropped connection leaves nothing half done**: the question goes on without its reader, and the memory then holds
  the whole answer, or nothing if it failed. Meanwhile `GET /api/analysis/chat` says `busy: true`: the client reads it
  again until it is `false`.
- After the first event, a comment line (`: keep-alive`) is sent every 15 s of silence. Before it, nothing is sent, not
  even the status: a connection lost at that moment looks like a server that does not answer. The client then reads the
  conversation as after any cut. A browser may also send the request again by itself: `409 chat_busy` is read the same way.
- With Groq the whole text comes in one piece.
- Without this header the route answers in one JSON block, as before.

### Limits and guarantees

| Item | Value |
|---|---|
| Tools | `lire_document` (only when `document_readable`), `calculer`, `rechercher_rag` (the demo only, see below). Nothing else is registered: no tool records a finding, approves, rejects or exports |
| Model calls per question | 3 at most (then a fixed message) |
| Tool result sent to the model | 2 500 characters at most, with a visible « résultat tronqué » notice |
| Memory sent to the model | last 3 exchanges about the analysis, among the 10 kept, each answer cut to 800 characters |
| Answer | `max_tokens` of the `chat` role on Together (2 048 by default, `LLM_MAX_TOKENS_CHAT`), 1 024 on Groq; `temperature` 0.2 |
| Provider retries | 2 per model call (own provider, `chat` role). The application never resends a question |

- The analysis (answer, findings with type, text, figure, formula, source, agent and the
  fictitious flag, actions with their status, « rapport disponible », document names) goes
  to the model as data, in its own message, one line per item. The PDF text is never put
  in it: the model reads a part only through `lire_document`.
- `rechercher_rag` is only offered about the file of the demo, `data/bilan.pdf`, or about a loaded analysis that used the
  internal data (`fictitious_agents` not empty): the demo again, or an analysis saved before DAT-13.
- When `rechercher_rag` succeeded, the code adds a last line saying that the internal
  extracts are fictitious demo data.
- Neither the question nor the answer is logged (only lengths, tool names, tokens).
- `spoken` (CTR-04): optional boolean of the request, `false` by default, returned as is in
  `ChatReply` (`"spoken": true`). Any other value (text, number, `null`) gives `400 invalid_request`.
  For this question only, the model also gets the rules of a voice answer (VOI-04,
  `backend/prompts/chat_spoken.md`): one to three short sentences, without list nor mark, the source said in
  the sentence. The answer has the same format, is stored in the same memory, and the model can still break a rule.

## Project file (`/api/project/export` and `/api/project/import`, UX-05)

The user keeps an analysis in one file and loads it again later: the balance sheet as it was read, the analysis and the
conversation. Format: [echo_project.md](schemas/echo_project.md) (CTR-03). Implemented in
[project_file.py](../backend/agents/project_file.py), tested in `jarvis_tests/test_project_file.py`,
[D61](decisions/D61-project-export-import.md). In the React screen: « Enregistrer l'analyse » and
« Charger une analyse » (UX-06, [D70](decisions/D70-project-file-on-screen.md)).

**`GET /api/project/export`** gives `projet_echo.json`, of a complete analysis only. A chat question may be running: its
answer is not in the file. The questions about an image (REV-02) are not in it either: `chat` can be empty while the screen
shows a conversation.

| HTTP | `code` | When |
|---|---|---|
| 409 | `nothing_to_export` | no analysis, an error, an incomplete analysis; or an older file, loaded before, that was changed so that its project could not be loaded again. The message says which, in French |
| 409 | `analysis_running` | an analysis is running |

**`POST /api/project/import`** checks the whole file, then replaces the analysis on the screen, as
`/api/analysis/saved` does: every action waits for a new approval, the report starts with « Analyse enregistrée », and the
chat cannot read the PDF again. **A file that is refused changes nothing.**

| HTTP | `code` | When |
|---|---|---|
| 400 | `unknown_version` | the file comes from another version of Echo: « Ce fichier vient d'une autre version d'Echo (version 2) : il ne peut pas être chargé ici. » |
| 400 | `invalid_project` | not a project of Echo (an older saved analysis has its own route), or a project that was damaged or changed: form, dates, an amount used by a calculation that is not the one of the balance sheet of the same file, an approval written in it, a content that Echo could not show |
| 409 | `analysis_running`, `chat_busy` | an analysis or a question is running |
| 413, 415 | `payload_too_large`, `unsupported_media_type` | |

- **The past conversation is shown, and never given to the model**: anyone can edit the file. See `restored` above.
- These two routes log nothing of the file: a refusal logs its code and the step that failed (`json`, `schema`,
  `amounts`…).
- **The file proves nothing**: it is not signed. Someone who changes a sentence or a result in it changes the report. Only
  the amounts used by a calculation are compared with the balance sheet.

---

# Question about an image (REV-02)

`POST /api/analysis/chat/image`, implemented in `backend/agents/image_chat.py` and `backend/api.py`, tested in
`jarvis_tests/test_image_chat.py` and `jarvis_tests/test_api_image.py`. Decision:
[D62](decisions/D62-image-questions.md). The answer joins the conversation of `GET /api/analysis/chat`, but **a separate
call gives it, which does not know the analysis**, and the model of the chat never receives it.

Request (`application/json`):

```json
{"question": "Quel est le total ?", "image": "data:image/jpeg;base64,/9j/4AAQ…"}
```

- `question`: as for the chat, 1 to 1 000 characters.
- `image`: required **for every question, the next ones about the same image too**: the API keeps nothing of it. A data URL
  of a JPEG or a PNG, 4 MB at most once encoded. The screen makes it smaller before (2,048 pixels at most, JPEG). An address
  (`https://…`) is refused.

Response `200`: `answer`, `messages`, `llm_calls` (1) and `total_tokens`, as for the chat. `tools` is `["image"]`: this is how
the screen and the code recognize what was read in an image. The text ends with a reminder added by the code.

Errors: those of the chat, and:

| HTTP | `code` | When |
|---|---|---|
| 400 | `invalid_image` | Not a data URL, neither JPEG nor PNG, or bytes that are not those of its type |
| 413 | `payload_too_large` | Image over 4 MB once encoded |
| 502 | `image_refused` | The provider did not accept the image (its 400, 413, 415 or 422) |

- The model receives its instructions (`backend/prompts/image.md`), the last 3 questions about images with their answers cut
  to 800 characters, « [image envoyée précédemment] » in the place of their image, then the question and the image. No tool.
- `max_tokens` of the `image` role (`LLM_MAX_TOKENS_IMAGE`: 2 048 on Together, 1 024 on Groq), `temperature` 0, one call,
  2 retries of the provider, no fallback model.
- The logs hold sizes and tokens only. No streaming.

---

# Voice API (CTR-04)

Version: 1.1. Implemented in `backend/api.py` (`add_voice_routes`) and
`backend/voice/` (`contract.py`: limits, `Transcript`, `Speech`, `Timing`, `VoiceProvider`;
`audio.py`: type and duration checks; `stub.py`: fixed answers; `together_http.py`: the calls to
Together). Tested in `jarvis_tests/test_api_voice.py`. Decision: [D29](DECISIONS.md). A route that has a
real provider has a « Real provider » part below.

The general rules of « Balance sheet analysis API (React screen) » apply: `Host`, `Origin`,
`X-Echo: 1` on every `POST`, `nosniff`, `no-store`, the error body `{"error": {"code", "message"}}`
with a French message. The voice routes do not touch the analysis or the chat: they are not
blocked by `analysis_running` or `chat_busy`.

## Stub mode and availability

- `VOICE_STUB=1` (exactly `1`; environment or `.env`, read at each call): both routes answer with
  fixed data, `"stub": true`. The fixed transcription is « Transcription factice : la dictée n'est
  pas encore branchée. »; the fixed audio is a 0.6 s WAV tone (16 kHz, mono, 16 bits), generated in
  memory.
- Any other value, or no variable: the injected provider (`create_app(voice_provider_factory=...)`), else
  the real provider of the route, answers, `"stub": false`. A route without any answers
  **`501 not_implemented` before the body is read**: never a fake transcription, the audio is not
  even read.
- The screen knows it gets a stub answer from the `stub` field of the body (always present), never
  from the text.
- A provider that cannot be built gives `503 setup_error`.

## POST /api/voice/transcribe

Request: the raw audio as the body (no multipart, which would write it to disk).

- `Content-Type`: `audio/wav`, `audio/webm`, `audio/ogg` or `audio/mp4`, compared **without its
  parameters** and case-insensitively: `audio/webm;codecs=opus` (what `MediaRecorder` sends) is
  `audio/webm`. Any other type: `415`.
- The first bytes must match the declared type (`RIFF…WAVE`, EBML `1A45DFA3`, `OggS`, `ftyp` at byte
  4), else `415`: a file that lies about its type is refused before any provider call.
- Optional query `?language=fr`. **Only `fr` is accepted** (VOI-01 forces French); any other value,
  empty included, gives `400`.
- 10 MB at most (`413`, checked on `Content-Length` and while reading, with or without it).
- 60 s at most (`422 audio_too_long`). For a WAV the duration is computed from **the bytes really
  received** after the `data` chunk header, never from the size the header announces. A WAV whose
  header cannot be read gives `415`. For every format, the duration given by the real provider is checked too,
  **after** the call and with a margin of 1 s (a recorder stopped at 60 s gives a little more): over it, the
  transcription is not returned. WebM, Ogg and MP4 have no other measure, and the stub does not measure them.

Response `200`:

```json
{"text": "Transcription factice : la dictée n'est pas encore branchée.", "language": "fr",
 "duration_ms": 1500, "stub": true}
```

`duration_ms`: the duration given by the provider, else the WAV measure, else `null` (a compressed
format in stub mode, or a provider that gives none). The screen shows `text` in an editable field before sending it (VOI-02).
**`text` can be empty**: the model heard nothing. It is one line, without control characters, and can be
longer than the 1 000 characters of a chat question.

### Real provider (VOI-01)

`voice/stt.py`, decision [D39](decisions/D39-dictation-whisper.md): model of the `dictee` role (`STT_MODEL`,
`openai/whisper-large-v3` by default) on Together, whatever `LLM_PROVIDER` is, with `TOGETHER_API_KEY`
(`503 setup_error` without it). French is always sent: without a language, the service assumes English.
**The recording leaves the computer**: it is sent to Together.

Time limits (`504`): 5 s to connect to an address of the service, 30 s to send the recording, 30 s without an
answer, 45 s for an answer that keeps coming. One new attempt when the service says it is unavailable (500, 502, 503,
529), cannot be reached or cuts its answer, and only if this took less than 10 s: the recording is then sent, and may
be paid, twice. None after a quota, a refusal or a time limit.

## POST /api/voice/speak

Request (`application/json`, parameters allowed, 32 KB at most):

```json
{"text": "Bonjour. Voici la réponse.", "voice": "ff_siwis", "format": "wav"}
```

- `text`: 1 to 5 000 characters once trimmed, no control character except line break and tab.
- `voice`: optional, the configured voice (`TTS_VOICE`, `ff_siwis` by default); any other: `400`.
- `format`: optional, `wav` only in v1; any other: `400`.

Response `200`:

```json
{"audio": "UklGRiRLAABXQVZF…", "format": "wav", "mime_type": "audio/wav", "voice": "ff_siwis",
 "duration_ms": 600, "timings": [{"text": "Bonjour.", "start_ms": 0, "end_ms": 192},
                                 {"text": "Voici la réponse.", "start_ms": 192, "end_ms": 600}],
 "stub": true}
```

- `audio`: the audio in base64 (standard alphabet, padded).
- `timings`: one entry per sentence, ordered, `0 <= start_ms <= end_ms <= duration_ms`. A provider
  that gives none returns `[]`. In stub mode the duration is shared in proportion to the length.
  With the real provider `text` is the cleaned sentence actually spoken, its figures in words.
- A text without any word (`***`, emojis only) gives `400 invalid_request`: there is nothing to say.

### Real provider (VOI-03)

`voice/tts.py`, decision [D40](decisions/D40-speech-kokoro.md): model of the `voix` role (`TTS_MODEL`,
`hexgrad/Kokoro-82M` by default) with its voice (`TTS_VOICE`) on Together, whatever `LLM_PROVIDER` is, with
`TOGETHER_API_KEY` (`503 setup_error` without it). **The text leaves the computer**: it is sent to Together.

- **Cleaning** (`voice/speech_text.py`, `voice/spoken_figures.py`): titles, lists and table lines become sentences;
  bold, links and emojis disappear; amounts, percentages and dates are written as they are said (`20,00 %` is « vingt
  pour cent »); a formula is « formule affichée à l'écran ». A list of allowed characters comes last: a symbol
  without a rule is dropped, not pronounced.
- **Calls**: sentences are grouped by 300 characters, 4 calls at most at the same time, and joined in order. The
  timings are exact at the limits of a group and shared in proportion to the length inside it. A missing group
  is an error, never a speech with a hole.
- **Length**: over 12 000 characters once in words, the voice stops and says « La suite est à l'écran. »
- **Fallback order**: with `TTS_FALLBACK_MODEL` **and** `TTS_FALLBACK_VOICE`, this second model speaks when the first
  one fails, except when the account itself is refused (401, 402, 429): it is the same one. `voice` tells which one
  spoke. A provider that failed is tried last for 60 s. None by default.
- **Time limits** (`504`), for each call: 5 s to connect to an address of the service, 30 s to send the text, 30 s
  without an answer, 45 s for an answer that keeps coming. One new attempt when the service says it is unavailable
  (500, 502, 503, 529), cannot be reached or cuts its answer, and only if this took less than 10 s: the text is then
  sent, and may be paid, twice. None after a quota, a refusal or a time limit. A long text makes several calls: the
  screen asks for one short part at a time (VOI-05).

## Errors

| HTTP | `code` | When |
|---|---|---|
| 400 | `invalid_request` | empty audio, language other than `fr`, empty or too long text, text without any word, control character, unknown voice or format, unreadable JSON, `spoken` not a boolean |
| 413 | `payload_too_large` | audio over 10 MB, speech JSON over 32 KB |
| 415 | `unsupported_media_type` | type outside the list, content that does not match the declared type, unreadable WAV header, speech body not JSON |
| 422 | `audio_too_long` | audio over 60 s |
| 429 | `rate_limited` | provider quota |
| 501 | `not_implemented` | `VOICE_STUB` is not `1` and no provider is plugged in |
| 502 | `provider_error` | key refused, no credit left, model access denied, unknown model, provider refused the call |
| 503 | `provider_unavailable` | network failure or provider down |
| 503 | `setup_error` | the provider cannot be built |
| 504 | `timeout` | the provider did not answer in time |
| 500 | `internal_error` | unexpected error, no stack trace, never the provider text |

## Privacy

- The audio, the transcription, the text to speak and the base64 are **never logged**. One line per
  call, numbers and identifiers only: `voice_transcribe status=200 stub=… mime=… bytes=… duration_ms=…
  total_ms=…`, `voice_speak status=200 stub=… chars=… bytes=… duration_ms=… total_ms=…`. A refused
  or failed call (any error of the table, 501 included) logs `voice_transcribe` or `voice_speak` with
  `status=… code=… stub=… total_ms=…` only: never the type, text or body sent by the client. A
  provider failure also logs `voice_failed` with the exception type, the HTTP status of the provider and the
  code only; a new attempt logs `voice_retry` with the exception type.
- Nothing is written to disk: the body is read into memory, the WAV is parsed in memory, the stub
  audio is generated in memory. A real provider keeps the audio in memory too; if a file is
  unavoidable, it goes through `TempFileManager.temp_file(...)` (`backend/services/temp_files.py`),
  which removes it even on error.

## What the VOI tickets read here

| Ticket | Reads | Notes |
|---|---|---|
| VOI-01 real transcription | `VoiceProvider.transcribe(audio, mime_type, language)`, `Transcript`, `fr` only, 10 MB and 60 s, error table, privacy rules | checks the duration of WebM, Ogg and MP4 from the provider |
| VOI-02 dictation in the chat | accepted types with parameters, `stub`, `duration_ms` possibly `null`, error codes | works against the stub |
| VOI-03 real speech | `VoiceProvider.speak(text, voice, format)`, `Speech`, `Timing`, `timings` per sentence | text cleaning, sentence split, `health()` and the fallback order belong to VOI-03, which extends `VoiceProvider`; the factory may return a fallback chain behind the same interface |
| VOI-04 spoken prompt | `spoken` of `POST /api/analysis/chat` | the prompt variant is VOI-04 |
| VOI-05 read aloud | the JSON of `speak` and its base64 audio | works against the stub; see the limits below |
| VOI-06 live conversation | `transcribe` with a WAV of 16 kHz, called again with the whole sentence while it is being said; `speak` called sentence by sentence; 30 s at most for one question, under the 60 s limit | the durations, shown with `?debug=1` only, are measured by the screen, network included ([D67](decisions/D67-voice-conversation.md)); see the limits below |

## Known limits

- **Text to split before `speak` (VOI-05)**: one call takes 5 000 characters at most. A chat answer
  that is not spoken can be longer (2 048 tokens, about 8 000 characters): the screen splits it
  (by paragraph or sentence) and calls `speak` once per part.
- **Streamed chat for VOI-06**: sending the first sentence to speech « as soon as it is generated » uses the
  streamed answer of the chat (UX-08), whose `restart` event says that a sentence was not the answer.

---

# Analysis contract v2 (CTR-02)

> **Served on request (servie sur demande).** Since INT-01 ([D36](DECISIONS.md)), the routes of
> `backend/api.py` that return the analysis serve this format with `?contract=2`: the React screen asks
> for it. Without the parameter they serve the v1 `result` of « Balance sheet analysis API (React
> screen) », still the default. v1 is also the answer to `?contract=2` when v2 would say less: no value
> computed by the code, or a limit without code.

Version: 2.0.0 (`contract_version`). Files:

- Schema: `docs/schemas/analysis_v2.schema.json` (JSON Schema Draft 2020-12, `$defs/finding`,
  `$defs/source`, `$defs/input`, `$defs/balance_sheet_field`).
- Example: `jarvis_tests/fixtures/analysis_v2.json`, an analysis of the former demo balance sheet
  (Mirabel Équipements SAS, fictitious, kept as is by DAT-11): 10 findings whose balance sheet
  values match `jarvis_tests/fixtures/balance_sheet_complete.json` (CTR-01), whose internal value
  (share of client CL-001, 38.0 %) matches `data/internal/`, and one real sector value read once
  from data.economie.gouv.fr.
- Code: `backend/analysis_v2.py` (the `result`), `backend/agents/findings_v2.py` (the findings) and
  `backend/agents/limits_v2.py` (the limits).
- Tests: `jarvis_tests/test_analysis_contract_v2.py` (schema, cross-checks, this document) and
  `jarvis_tests/test_result_v2.py` (what the API serves, checked against the schema).

The View envelope (`status`, `elapsed_s`, `document`, `progress`) does not change. Only `result`
changes.

## Finding

```json
{
  "id": "F5", "agent": "bilan", "kind": "bad", "origin": "computed",
  "text": "Les créances clients représentent 79 jours de chiffre d'affaires, contre 46 en N-1.",
  "indicator_id": "efficiency.receivables_days",
  "value": {"number": 79.06, "unit": "days"},
  "formula_latex": "\\frac{\\text{Créances clients}_{N}}{\\text{CA}_{N}} \\times 365",
  "inputs": [
    {"field": "balance_sheet.assets.trade_receivables", "period": "n", "value": 1083000,
     "source": {"type": "balance_sheet", "document": "bilan.pdf", "page": 1,
                "label": "Créances clients", "fictitious": false}},
    {"field": "income_statement.revenue", "period": "n", "value": 5000000,
     "source": {"type": "balance_sheet", "document": "bilan.pdf", "page": 2,
                "label": "Chiffre d'affaires net", "fictitious": false}}
  ],
  "assumptions": ["Indicateur agrégé : rapport entre le solde des créances clients à la clôture et le chiffre d'affaires de l'exercice, un agrégat et non une mesure client par client. L'analyse par client exige les données facture par facture (feuille de route).",
                  "Base de 365 jours.",
                  "Créances clients TTC rapportées à un chiffre d'affaires HT : les deux bases ne sont pas homogènes.",
                  "Solde de clôture des créances, pas une moyenne de l'exercice.",
                  "Effet sur la trésorerie entre N-1 et N : CA N / 365 × écart de jours, à chiffre d'affaires constant. CA HT et créances TTC : le montant est la variation des créances TTC ; il ne se compare pas à un délai contractuel sans correction de TVA, dont le taux est inconnu."],
  "sources": [ "… the source of each input …" ],
  "fictitious": false
}
```

(The fixture's F5 also carries the two N-1 inputs that back « 46 en N-1 ».)

| Field | Type | Notes |
|---|---|---|
| `id` | `F<number>` | unique in the analysis; other findings and `pending_actions` refer to it |
| `agent` | text | the agent that recorded it, set by the code (as in v1) |
| `kind` | `good`, `bad`, `action` | |
| `origin` | `extracted`, `computed`, `ai` | see below |
| `text` | non-blank text | written by an agent, or by the code for a required indicator the agent left out (INT-01) or a finding that contradicts its figures (DAT-14); never cut |
| `indicator_id` | id or `null` | see « Indicator ids » |
| `value` | `{"number", "unit"}` or `null` | |
| `formula_latex` | raw LaTeX or `null` | no `$` delimiters: the screen adds them |
| `inputs` | list of `{field, period, value, source}` | the values `value` is made of |
| `assumptions` | list of texts, may be empty | conventions behind `value` (base of days, HT/TTC, closing balance…) |
| `sources` | list of typed sources, at least one | see « Sources » |
| `fictitious` | boolean | `true` when at least one source is fictitious |
| `figure_text` | optional non-blank text | INT-01, only when `value` is `null` (refused by the schema next to a value): the figure of the finding as a French text, to show as is (« 20,00 % contre une médiane de 20,44 % (exercice 2021), … »). Not a structured value: `origin` stays `ai` |
| `text_numbers` | optional list | each number of `text` and its sources, or an explicit « no source » marker: see « Numbers of the text » |

### What `origin` means

**`origin` qualifies `value` and its `inputs`, not the wording of `text`.** The sentence is written by
a model, or by the code for a required indicator the model left out (INT-01) or a finding that contradicts
its figures (DAT-14); `origin` says where the structured number comes from:

| | `extracted` | `computed` | `ai` |
|---|---|---|---|
| Meaning | `value` is one value read as is (balance sheet, internal file, dataset) | `value` is computed by the code from `inputs` | no structured value: the model only wrote `text` |
| `kind` | `good`, `bad` | `good`, `bad` | `good`, `bad`, `action` |
| `indicator_id` | required, equals `inputs[0].field` | required | id or `null` |
| `value` | required, equals `inputs[0].value` (× `unit_multiplier` for the balance sheet) | required | `null` |
| `formula_latex` | `null` | required | `null` |
| `inputs` | exactly 1 | at least 1 | none |
| `sources` | include the input's source; no `none` | include every input's source; no `none` | at least 1; `none` allowed |

- A number in a structured field always comes from a document or from the code, never from the
  model. A figure quoted by the model stays in `text`, with its source.
- `action` exists only for `ai`. Its `indicator_id` may name the indicator it targets.
- The equalities the schema cannot express (value = input, input source listed in `sources`,
  recomputation) are checked by the contract test.
- Backend (DAT-09): `origin` is not a field of a finding but a read-only property of
  `agents.findings.Finding`, deduced from what the code filled (`value` + `formula_latex` +
  inputs: `computed`; `value` + one input, no formula: `extracted`; no `value`: `ai`). The model
  can never give it, nor a structured value. A free calculation of `calculer` (`origine:
  "adhoc"`) never fills `value`: a finding that quotes it is `ai`. The numbers the model writes
  in `text` are never checked by the code and never certified by `origin`.
- `agents/findings_v2.py` serializes the findings as CTR-02 objects: `id` (`F` + position in
  recording order), `agent`, `kind`, `origin`, `text`, `indicator_id`, `value`, `formula_latex`,
  `inputs`, `assumptions`, `sources`, `fictitious` and `text_numbers` (DAT-08). `analysis_v2.py`
  serves them (INT-01) and adds `figure_text`. A free formula written by a model (v1 `formule`) has no
  place in v2 and is not served.

### Inputs

| `source.type` | `field` | `period` |
|---|---|---|
| `balance_sheet` | a CTR-01 path among the 37 of `$defs/balance_sheet_field` (e.g. `income_statement.revenue`) | `n` or `n_minus_1` |
| `internal` | `internal.<file>.<column>` (e.g. `internal.crm_clients.part_ca_n_pct`) | `n` or `n_minus_1`, the period of the column |
| `external` | `external.<dataset>.<field>` (e.g. `external.ratios_inpi_bce_sectors.credit_clients_jours_q50`) | `null`: the date is `source.data_date` |

- A `balance_sheet` input is allowed only when the CTR-01 field has the status `reported` for that
  period, and its `value`, `page` and `label` are those of CTR-01. A `missing` or `ambiguous` value
  never becomes an input: the indicator is not computed and a limit
  `indicator_not_computable` says so (CTR-01 rule 1).
- An `internal` input's `source.locator` names the row and the column (e.g.
  `client_id CL-001, colonne part_ca_n_pct`).

### Sources

| `type` | Fields (all required) |
|---|---|
| `balance_sheet` | `document`, `page`, `label` (the CTR-01 `{page, label}`), `fictitious` |
| `internal` | `document` (path under `data/internal/`), `locator` (row and column, or the e-mail), `fictitious` |
| `external` | `provider`, `dataset`, `locator`, `data_date` (`YYYY`, `YYYY-MM` or `YYYY-MM-DD`: the period the data describes), `retrieved_at` (`YYYY-MM-DD`: the day it was read), `fictitious` |
| `finding` | `finding_id`, `fictitious` (the flag of the cited finding); no cycle between findings |
| `none` | `reason` |

- **A missing source is explicit, never silent**: `sources` cannot be empty, and a finding with no
  source has exactly one `{"type": "none", "reason": "…"}`. `none` is allowed only for `ai`.
- **Fictitious data** (« DONNÉES FICTIVES » in v1): every source that carries data has
  `fictitious`; the finding's `fictitious` is `true` when at least one of its sources is. Every
  finding of an agent in `fictitious_agents` is fictitious (empty in a new analysis of any other file than the demo, DAT-13). `fictitious_agents` and
  `fictitious_notice` are unchanged. A screen shows a badge from `fictitious`; the report writes
  the « DONNÉES FICTIVES » mention itself.

### Numbers of the text

Since DAT-08 the code, never the model, checks every number written in `text` (D24). During each
agent's run it keeps a **register of evidence**: the values the code produced or read, each with
its typed sources (`agents/evidence.py`):

| Origin | Values | Source |
|---|---|---|
| `calculer` with an indicator | result N and N-1, their gap, every input (× `unit_multiplier`) | `balance_sheet` of the inputs |
| `calculer` with `efficiency.receivables_days` (DAT-06) | the `montant` of `effet_tresorerie` | `balance_sheet`: receivables and revenue, N and N-1 |
| `calculer` with a free formula | its result, only when every operand is evidence (or 100, 365, 360, 12) | sources of the operands |
| `lire_table` | every numeric cell | `internal`, locator `client_id CL-001, colonne part_ca_n_pct` |
| `rechercher_rag` | the numbers of the excerpts | `internal`, locator `e-mail du 2025-10-20, client CL-001` |
| `lire_reference_secteur` | every sector ratio | `external`, `data_date` = exercice, `retrieved_at` = day of reading |
| comparison lines of the code (Benchmark, INT-01) | the margin of the company; its gap with the median, in points | `balance_sheet` of the inputs; the same lines and the `external` median |
| existing findings given to the agent | `value` and the sourced numbers of their `text` | `finding` (never a fictitious finding for an agent on real data) |
| CA N added by the code (Benchmark), indicator computed by the Bilan builder | the value and its inputs | `balance_sheet` |

The numbers of `text` are found by `agents/text_numbers.py`: French formats (thousands separated by
a space, U+00A0 or U+202F, decimal comma; a dot is a thousands separator only in repeated groups of
three digits, `1.083` keeps both readings), signs, `%`, `points`, `jours`, `€` / `EUR` with `k€`,
`M€`, `Md€`, `millions`. Ranges give their unit to both numbers. Years (1900 to 2100 written
alone; « 2000 € » is an amount), dates, NAF codes, identifiers (`CL-001`, `F7`, `N-1`), ordinals,
dotted identifiers and order numbers right after « Priorité » (« Priorité 1 — … »; « priorité aux
3 clients » and an amount after the label stay figures) are not figures. Numbers written in words are not detected.

A number matches an evidence when the gap stays within half a unit of its last written digit
(« 79 » = 79,06, « 80 » does not; « 1,1 M€ » = 1 083 000), in absolute value (« baisse de 12 % » =
−12), with a compatible unit (`%` only a percentage, `points` a percentage or a gap in points,
`jours` days, `€` the currency; no written unit: any). When several evidences match: the entries of
the finding's own indicator win; then an exact match wins over a rounding; the same value is cited
with all its sources; different values make the number `ambiguous` and no source is chosen.

`text_numbers` (`$defs/text_number`, optional in the schema, always written by the backend):
`{text, start, end, value, unit, status, source_refs, reason}`. `status` `sourced`: `source_refs`
are indexes in `sources` (never a `none`), `reason` is `null`. `no_source` or `ambiguous`: the
explicit marker of a number without source, `source_refs` empty, `reason` required. A number never
found is attributed to nothing: not in `sources`, not in the v1 `source`.

`sources` of a finding: the sources of its inputs when it has a structured value, then those of
its sourced numbers; without structured value, those of its sourced numbers, else (a Bilan action
without any number) the inputs of the indicator it targets, else one `none` with its reason (« Constat
sans chiffre », « Aucun chiffre du texte ne correspond à une donnée lue par le code »). A finding
recorded without register (saved before DAT-08) gets the sources of its inputs or `none`, and every
number `no_source`.

### Value

`{"number": <number>, "unit": <unit>}`. `unit` is an ISO 4217 code (`EUR`), `percent`, `days`,
`ratio`, `months` or `count`. `percent` is in points (19,05 % is `19.05`). Amounts are in currency
units. Computed values are rounded to 2 decimals. The screen formats the number (« 19,05 % »).

### Indicator ids

Pattern `^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$`. Those computed from the balance sheet are the ones of the
indicator library (DAT-04), [registry.py](../backend/indicators/registry.py). The `benchmark` one below only exists in the example.

- extracted from the balance sheet: the CTR-01 path (`balance_sheet.assets.cash`);
- extracted from an internal file or a dataset: `internal.<file>.<column>`,
  `external.<dataset>.<field>`;
- computed: `<domain>.<name>`, domains `growth`, `profitability`, `efficiency`, `liquidity`,
  `solvency`, `concentration`, `benchmark`.

Ids used in the fixture:

| `indicator_id` | origin | Formula |
|---|---|---|
| `balance_sheet.assets.cash` | extracted | |
| `balance_sheet.liabilities.bank_overdrafts` | extracted | |
| `internal.crm_clients.part_ca_n_pct` | extracted | |
| `growth.revenue_yoy_pct` | computed | (CA N − CA N-1) / CA N-1 × 100 |
| `profitability.net_margin_pct` | computed | résultat net N / CA N × 100 |
| `efficiency.receivables_days` | computed | créances clients N / CA N × 365 |
| `benchmark.receivables_days_gap_vs_sector_median` | computed | créances clients N / CA N × 365 − médiane du secteur |

`efficiency.receivables_days` is a ratio of balances (closing receivables, VAT included, over a
revenue without VAT). It is never worded as a payment behaviour (« les clients paient en … »):
« les créances clients représentent N jours de chiffre d'affaires ».

Since DAT-06 ([D25](DECISIONS.md#d25-receivables-days-named-as-an-aggregate-cash-effect-computed-by-the-code)) its names are
« Créances clients en jours de chiffre d'affaires (agrégé) » / « Receivable days (aggregate) », and
its first assumption is the explanation of the aggregate (closing balance over the revenue of the
year, not a per-customer measure; per-customer analysis needs invoice-level data). The real
per-customer delays of the CRM (`crm_clients.csv`) are another datum and keep their names.

For this indicator in period `n`, when N-1 is computed, the result of `calculer` (sent to the model,
not served by a route) also has an `effet_tresorerie` block, computed by the code
(`indicators.cash.cash_tied_up`: CA N / 365 × gap of the exact days N-1 → N, at constant revenue):

```json
"effet_tresorerie": {"sens": "trésorerie immobilisée", "montant": 454666.67, "unite": "EUR",
                     "formule": "5000000/365*(1083000/5000000*365-527800/4200000*365)",
                     "formulation": "trésorerie immobilisée à chiffre d'affaires constant"}
```

`sens` is « trésorerie immobilisée » (amount > 0) or « trésorerie libérée » (amount < 0); `montant`
has no sign; `formule` gives the signed amount. No block when the amount is zero, N-1 is not
computable or the currency is not reported. The amount is evidence (D24) with the four balance
sheet lines as sources. Revenue is HT and receivables TTC: the amount is the change of the TTC
receivables at constant revenue; no VAT correction (rate unknown), said by the last assumption.

## Analysis (`result`)

| Field | Notes |
|---|---|
| `contract_version` | `"2.0.0"` |
| `findings` | flat list, in recording order. The screen groups them by `kind` |
| `limits` | `[{code, text, indicator_id?, fields?}]`, written by the code (`agents/limits.py`): one entry per sentence of the v1 « Limites », same text, same order (`agents/limits_v2.py`). `code`: `incomplete`, `silent_agents`, `revenue_missing`, `no_synthesis`, `naf_unofficial`, `sector_year`, `fictitious_data`, BEN-01 (D31, added at the end of the list): `naf_user_input`, `naf_sirene`, `naf_not_rev2`, `naf_lookup_failed`, `siren_mismatch`, `fictitious_document` (the sentence of the NAF choice, same text as in « Limites »); BEN-03 (D32, added at the end of the list, after those of the NAF choice): `sector_local_copy` (sector ratios read in the local copy of real data because the source failed, with the day of the copy), `sector_data_stale` (sector exercice more than 2 years before the year of the analysis); BEN-04 (D33, added at the end of the list, after those of BEN-03): `sector_class_missing` (the NAF class is absent from the INPI sector ratios, so no sector comparison: « Comparaison sectorielle non réalisée : classe NAF XXXX absente des ratios INPI. »; since BEN-07 ([D73](decisions/D73-sector-cautions.md)), also a class of which only the net margin is compared: « Marge brute non comparée au secteur : … »); INT-01 (D36, added at the end of the list): `balance_sheet_not_used` (the balance sheet of the PDF could not be used, so the code computes no indicator: `text` gives the cause); `balance_sheet_inconsistent` (one per `error` anomaly shown, 5 at most, then one entry for « Et N autres incohérences … »: `text` is the « Incohérence du bilan : … » sentence, `fields` the CTR-01 line named by the check; also « Point à vérifier dans le bilan : … », without `fields`), `indicator_not_computable` (then `indicator_id` and `fields`, the CTR-01 paths that are missing or ambiguous, are required; when no CTR-01 line is at fault (division by zero, `unit_multiplier` or currency not reported, negative amount, no N-2), `fields` lists the indicator's required fields and `text` gives the real cause) |
| `pending_actions` | `[{index, agent, tool, arguments, status, finding_ids}]`: the tool calls awaiting human approval (`exporter_rapport`). `status`: `pending`, `approved`, `rejected`. `finding_ids`: the `action` findings the call carries out; always `[]` today (INT-01: the export concerns the whole analysis). Findings themselves have no approval status |
| `answer` | the Markdown answer, without the « Analyse enregistrée » notice and without the limits |
| `saved`, `saved_notice`, `error`, `incomplete`, `fictitious_agents`, `fictitious_notice`, `report_available`, `can_save`, `trace`, `trace_problems`, `llm_calls`, `total_tokens`, `documents` | unchanged from v1 |

The saved analysis file (`analyse_echo.json`) keeps format version 1 and its v1 `findings`
entries unchanged. Since DAT-09 it also has a `ctr02` block: `findings`, one object per finding in
the same order with exactly `indicator_id`, `period`, `value`, `formula_latex`, `inputs`,
`assumptions`, `sources` and `text_numbers` (DAT-08: the register of evidence is gone at load time,
they are never recomputed; never `origin`, deduced again at load time), and `limits`, the CTR-02
limits. A file without the block (saved before DAT-09) loads with every finding `ai` and no limit;
a block without `sources` and `text_numbers` (saved before DAT-08) loads, the sources being derived
as above. A block that does not hold together (missing or unknown key, other count, value on an
action, value without inputs, unknown limit code, `none` with another source or on a structured
value, unknown source type, a number reference out of range, a sourced number without source, a
number without source and without reason, a number not at its place in the text…) is refused like
any invalid file (« Analyse enregistrée invalide : … », `400 invalid_saved`).

## Breaking changes

Compared with the v1 `result`:

1. Finding `type` (`bon`, `mauvais`, `action`) becomes `kind` (`good`, `bad`, `action`).
2. `texte` becomes `text`.
3. `chiffre` (French formatted text such as « 19,05 % ») becomes `value` `{number, unit}`; the screen formats it. A figure the code did not compute becomes `figure_text`, a French text to show as is.
4. `formule` (free text) becomes `formula_latex`, `null` unless `origin` is `computed`. A formula written by a model is not served.
5. `source` (one free text) and `source_affichee` become `sources`, a list of typed sources; a missing source is an explicit `none`.
6. The « DONNÉES FICTIVES (démo, pas l'entreprise analysée) — » prefix is no longer written in a source; `fictive` becomes `fictitious`, on the finding and on each source.
7. `groups` (three fixed groups) becomes the flat list `findings`.
8. The `## Limites` section is no longer at the end of `answer`: it becomes `limits`.
9. `pending` becomes `pending_actions`: `status` in English (`pending`, `approved`, `rejected` instead of `en attente`, `approuvée`, `rejetée`) and new `finding_ids`.
10. New finding fields: `id`, `origin`, `indicator_id`, `inputs`, `assumptions`; new `contract_version`.
11. The model provides no structured value any more: `value`, `inputs` and `formula_latex` come only from a document or from the code. In v1 the model wrote `chiffre` and `formule` itself.
