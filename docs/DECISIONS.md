# Decision log

Every decision follows the same format: context, choice, consequence, limit. « To be
completed » marks information the team has not provided yet. « Not recorded »: nobody wrote down
other options at the time, and none is guessed afterwards. Overall architecture:
[ARCHITECTURE.md](ARCHITECTURE.md). Screen labels and model-facing texts are quoted in
French, as in the code.

From D37 on, each decision has its own file in [decisions/](decisions/README.md), so that parallel pull requests do
not conflict here.

| No. | Decision |
|---|---|
| D1 | The specialists are tools of the orchestrator |
| D2 | Tool calling through Groq, model set in `config.py` (provider superseded by D18) |
| D3 | Findings contract, source required |
| D4 | Human validation before export, enforced by the code |
| D5 | Fictitious data marked and kept apart by the code |
| D6 | No Synthèse finding without a non-fictitious finding |
| D7 | Documents kept in memory, size and page limits |
| D8 | Findings containing control characters refused |
| D9 | Fewer calls and fewer tokens (8 000 tokens per minute quota) |
| D10 | Saved analyses as a fallback, decisions put back « en attente » |
| D11 | React screen over a local FastAPI API, Streamlit as fallback |
| D12 | Calculations given to the `calculer` tool |
| D13 | Tests written before the implementation |
| D14 | Read-only text chat about the report |
| D15 | Request forecast from the real tokens, 7 000 threshold |
| D16 | One company: Mirabel, generated PDF, `.gitattributes` |
| D17 | Benchmark on the INPI-BCE sector ratios, no fictitious fallback for now |
| D18 | Together AI as default provider, one model per role, streamed calls |
| D19 | A specialist always records: last turn in final mode, 8 turns, revenue required, English words replaced |
| D20 | Revenue N and « Limites » written by the code, trace behind `?debug=1` |
| D23 | Origin of a finding deduced by the code, partial CTR-02 serialization, `ctr02` block in the saved file |
| D24 | A typed source for every number of a finding, checked by the code; `text_numbers` |
| D25 | Receivables days named as an aggregate, cash effect computed by the code |
| D26 | Report in tabs over one display model (v1 and v2), v2 fixture in development only, frontend tests without dependency |
| D27 | Detail panel of a finding: KaTeX on demand, numbers without source marked, component tests (Vitest, jsdom) |
| D28 | Execution journal: summarized arguments, attempt and error code |
| D29 | Voice API contract with stub endpoints: raw audio body, JSON speech, explicit `stub` flag, 501 without stub |
| D31 | NAF code from the official company id: typed code, then Sirene, then the agent; NAF 2025 never given to the Benchmark; no Sirene data for a fictitious document |
| D32 | Sector data dated by the code, local copy of real data when the source fails, incomplete exercices set aside |
| D34 | Demo company aligned with the persona: Sorvenac Distribution, NAF 46.39B typed, tests adapted to the new data |
| D35 | Plain language: indicator texts and glossary in the screen dictionary, optional `indicator_id` in v1, plain assumptions, finding sentences and limits |
| D36 | End-to-end analysis: balance sheet read before the agents, CTR-02 served on request, findings completed by the code |

---

## D1. The specialists are tools of the orchestrator

- **Context**: project rule, no fixed pipeline. The model must decide which agents to call
  and in which order.
- **Choice**: each specialist becomes a tool `agent_<name>` with one argument `mission`
  (`AgentTool`, [orchestrator.py](../backend/agents/orchestrator.py)). The only tools of the
  orchestrator are these agents. All share the same `RunState`. A specialist cannot call
  another agent (`validate_spec`).
- **Consequence**: adding or removing an agent means editing `ACTIVE_SPECIALISTS`. The
  orchestrator gets a compact result (4 000 characters at most) and the full findings stay in
  the `RunState`. A failing agent does not stop the others: the result is marked incomplete.
- **Limit**: the order (Synthèse last, Benchmark after Bilan) is asked only by the prompt.
  The calls requested in one model answer run one after the other, not in parallel. Two
  analyses can follow different paths.
- **Alternatives rejected**: a fixed pipeline (project rule, see the context). Others: not recorded.

## D2. Tool calling through Groq, model set in `config.py`

- **Context**: the project starts from the repository given by the teacher, already based on Groq.
- **Choice**: `GroqLLMProvider` adapter ([groq_provider.py](../backend/providers/groq_provider.py))
  behind the `LLMProvider` interface ([base.py](../backend/providers/base.py)). Default
  model: `qwen/qwen3.8-27b` (`LLM_MODEL`, [config.py](../backend/config.py)), which the team
  checked handles tool calling. `reasoning_effort` is `none` by default; both settings can
  be changed in `.env`. One way to create the client: `build_groq_client()` / `build_agent_llm()`.
- **Consequence**: `max_tokens=4096` per call. One retry on the Groq error `tool_use_failed`.
  The SDK itself retries 429, 5xx and timeouts (5 times).
- **Limit**: the free tier is limited to 8 000 tokens per minute and 1 000 requests per day.
  On qwen3 models, reasoning tokens count as answer tokens. **Since JAR-02, Together AI is
  the default provider and Groq the alternative provider (D18)**; this decision still
  describes the Groq path (`LLM_PROVIDER=groq`).
- **Alternatives rejected**: Not recorded.

## D3. Findings contract, source required

- **Context**: every finding shown to the user must have a source.
- **Choice**: reserved tool `enregistrer_constats`, added by the code to every specialist,
  with the schema `{"constats": [{type, texte, source, chiffre?, formule?}]}`
  ([findings.py](../backend/agents/findings.py)). `type` is `bon`, `mauvais` or `action`,
  and `texte` and `source` cannot be empty. The code adds the agent name itself. All or
  nothing: one invalid finding refuses the whole batch, and the error goes back to the model.
- **Consequence**: the screen, the report and the API always show a source. The agent
  stops as soon as its findings are recorded (D9).
- **Limit**: the code checks that a source is present, not that it is right.
- **Alternatives rejected**: Not recorded.

## D4. Human validation before export, enforced by the code

- **Context**: exporting the report is an action with a side effect. It must not depend
  on the goodwill of the model.
- **Choice**: `exporter_rapport` has `requires_confirmation=True`
  ([synthese.py](../backend/agents/specialists/synthese.py)). The loop never runs it and
  puts it in `state.pending` ([loop.py](../backend/agents/loop.py)). `approve` / `reject`
  decide only once ([agent.py](../backend/agents/agent.py)). The API returns 403
  `approval_required` on `/api/analysis/report` until the export is approved
  ([api.py](../backend/api.py)).
- **Consequence**: the Markdown report is built in memory after approval
  ([report.py](../backend/agents/report.py)). A new analysis clears the previous result
  and its decisions.
- **Limit**: nobody knows who approved (local use, no account). The time shown next to
  « Approuvé » exists only in the browser. `ApprovalGate`
  ([approval.py](../backend/agents/approval.py)) is not used in the real flow.
- **Alternatives rejected**: Not recorded.

## D5. Fictitious data marked and kept apart by the code

- **Context**: some agents use invented data (today the Interne agent; the Benchmark
  agent until MVP-14, D17). It must not pass for the analysed company.
- **Choice**: key `donnees_fictives: True` in the SPEC of the agent. The code
  ([agent.py](../backend/agents/agent.py), [orchestrator.py](../backend/agents/orchestrator.py)):
  - prefixes the source of each finding with « DONNÉES FICTIVES (démo, pas l'entreprise analysée) — »;
  - does not pass the fictitious findings to the agents on real data (Bilan, Benchmark,
    Synthèse) and refuses a finding marked fictitious coming from them;
  - ends the « Limites » section with the line « Données fictives : … » (D20);
  - fills `fictitious_agents`, which shows a banner and the « Fictif » badge.
- **Consequence**: Synthèse does not get the fictitious findings among its existing
  findings, and a finding marked « DONNÉES FICTIVES » that it would send is refused.
- **Limit**: keeping the fictitious findings out of the three sections of the final answer
  relies only on the orchestrator prompt. The code does not filter its text, nor the
  missions it writes.
- **Since DAT-13** ([D66](decisions/D66-demo-data.md)): these agents only exist for the demo, never for another balance sheet.
- **Alternatives rejected**: Not recorded.

## D6. No Synthèse finding without a non-fictitious finding

- **Context**: without any finding on the analysed company, Synthèse has nothing to
  synthesize and may invent.
- **Choice**: key `necessite_constats: True`. If no non-fictitious finding exists when it
  is called, the code removes the `enregistrer_constats` tool and adds to its task « Aucun
  constat sur l'entreprise analysée : n'enregistre aucun constat, demande seulement
  l'export du rapport. ». If it is still the case at the end, the « Limites » section gets
  « Synthèse non réalisée : aucune donnée sur l'entreprise analysée. »
  ([orchestrator.py](../backend/agents/orchestrator.py), [limits.py](../backend/agents/limits.py)).
- **Consequence**: a forced call to the removed tool is refused as an unknown tool. The
  export request and its validation remain possible. No extra model call.
- **Limit**: if Bilan and Benchmark both fail, Synthèse records nothing.
- **Alternatives rejected**: Not recorded.

## D7. Documents kept in memory, size and page limits

- **Context**: a balance sheet is sensitive data. The model reads a limited volume per tool result.
- **Choice**: 5 MB and 20 pages at most (`MAX_DOCUMENT_BYTES`, `MAX_DOCUMENT_PAGES`), checked
  before any model call. The text is extracted in memory and split into parts of 3 000
  characters. During the analysis, the agents read it through a context variable
  ([documents.py](../backend/agents/documents.py)). The API reads the PDF from the raw request
  body, without multipart, because multipart would write it to disk ([api.py](../backend/api.py)).
  The file name is cleaned.
- **Amendment (MVP-17, chat)**: the API keeps in memory the **extracted text** of the last
  uploaded PDF, after the end of the analysis, so the chat can reread it with
  `lire_document` ([api_session.py](../backend/api_session.py)). It is replaced by the next
  analysis, cleared when a saved analysis or the example is loaded, and lost when the API
  stops. Nothing is written to disk.
- **Amendment (UX-04, [D55](decisions/D55-cited-page.md))**: the PDF itself is kept with its text, for the
  same time, so the screen can open the page a figure comes from.
- **Consequence**: a refused file stops the analysis without a model call (code
  `DOCUMENT_REFUSE`). A saved analysis keeps the name, pages and size, never the text: the
  chat cannot reread the document of a reloaded analysis.
- **Limit**: the extracted PDF text is sent to the provider (Together by default, and
  through it the host of a passthrough model; Groq as the alternative) for the analysis, in
  the results of `lire_document`, then **again** each time the chat rereads a part.
  « Nothing on disk » holds for our application, not for the model provider. While the API
  runs, the text of the last balance sheet stays in its memory, 24 hours at most since
  [D46](decisions/D46-retention.md). The demo data is fictitious. Only PDFs with text are accepted: a scan
  is refused, even with a text in it since [D58](decisions/D58-scanned-documents.md). The agent reads the parts
  one by one, which costs one tool call per part.
- **Alternatives rejected**: multipart, which would write the file to disk. Others: not recorded.

## D8. Findings containing control characters refused

- **Context**: observed in a real run, the model wrote `\u000e9` instead of `é` in its JSON
  arguments, which corrupted the accents.
- **Choice**: any control character (Unicode category `Cc`, except line break and tab) in a
  field of the finding is refused. The error message names the field and the character, and
  asks to write the accents directly ([findings.py](../backend/agents/findings.py)).
- **Consequence**: no corrupted text reaches the screen or the report.
- **Limit**: the whole batch is refused and the model must resend it, which costs one more
  call. Other forms of corruption are not detected.
- **Alternatives rejected**: Not recorded.

## D9. Fewer calls and fewer tokens (8 000 tokens per minute quota)

- **Context**: on the free Groq tier, every 8 000 tokens beyond the first minute added about
  one minute of waiting. About 85 % of the tokens are prompt tokens: system prompts, tool
  schemas, history.
- **Choice** (tested in `test_cost_reduction.py`):
  - `reasoning_effort` set to `none` (Groq);
  - the agent stops as soon as `enregistrer_constats` succeeds;
  - short orchestrator prompt;
  - short findings schema;
  - existing findings passed as one line each;
  - compact answer sent back to the orchestrator;
  - a single Groq client (since D18: one provider per role, built once).
  Writing rules for every agent: [agents/README.md](../backend/agents/README.md), §11.
- **Consequence**:
  - measures of 2026-11-30, with the **old provisional Bilan agent** (`qwen/qwen3.8-27b`,
    Groq): before the reductions, 16 calls, 39 400 tokens, 226 s, 14 HTTP 429; after, 13
    calls, about 27 500 to 28 000 tokens, 184 to 194 s, 7 to 9 HTTP 429;
  - real measure of 2026-12-01, with the **new Bilan agent** that reads the PDF (Groq): 16
    model calls, 39 003 tokens, 127 s summed over the four agents.

  The figures of November 30 are not directly comparable with those of December 1: the
  Bilan agent is not the same. Measures on Together: D18.
- **Limit**: the 127 s of December 1 are the sum of the durations of the four agents; the
  total duration that day was not recorded. An analysis is never restarted automatically.
- **Alternatives rejected**: Not recorded.

## D10. Saved analyses as a fallback, decisions put back « en attente »

- **Context**: the demo must not depend on the network or the provider.
- **Choice**: only a complete analysis without error can be saved as JSON
  ([saved_analysis.py](../backend/agents/saved_analysis.py)). On loading, the code adds the
  notice « Analyse enregistrée le … », which therefore cannot be removed by editing the file.
  Every action goes back « en attente », even if the file says « approuvée ».
- **Consequence**: no model call, no key needed. A human must validate again before getting
  the report. The file never contains the text of the documents. In the React screen, this
  is the demo plan B (« Charger une analyse »).
- **Limit**: the file is editable JSON. Its findings are shown as they are, and only the
  notice says it is a reloaded result. A tool unknown to the current version stays pending:
  approving it fails (500 `decision_failed`).
- **Alternatives rejected**: Not recorded.

## D11. React screen over a local FastAPI API, Streamlit as fallback

- **Context**: get a cleaner, more readable interface for the demo.
- **Choice**: React + TypeScript + Vite screen ([frontend/](../frontend)) over a thin FastAPI
  API, without business logic ([api.py](../backend/api.py),
  [api_session.py](../backend/api_session.py), contract: [API_CONTRACT.md](API_CONTRACT.md)).
  The Streamlit screen ([app.py](../backend/app.py)) stays as a fallback. Both use the same
  display functions ([analysis_view.py](../backend/analysis_view.py)).
- **Consequence**: the API listens on 127.0.0.1:8000 only. It checks Host and Origin and
  requires `X-Echo: 1` on every POST. The analysis runs in a thread and the screen polls
  the API every second. The model text is shown as plain text, without HTML.
- **Limit**: one analysis at a time, kept in memory: restarting the API clears it. During
  the analysis, the screen shows the model calls and, once each call has answered, the names
  of the tools it asked for (`progress[].tools`); the arguments, results and durations of the
  tools appear only in the trace, at the end. No authentication.
- **Alternatives rejected**: Not recorded.

## D12. Calculations given to the `calculer` tool

- **Context**: a language model computes badly in its head.
- **Choice**: tool `calculer(formule)` ([calculator_tool.py](../backend/agents/calculator_tool.py)),
  which parses the formula with `ast`: numbers, `+ - * /` and parentheses only, 200
  characters at most, result rounded to 2 decimals ([tools/calculator.py](../backend/tools/calculator.py)).
  The Bilan prompt asks to copy the formula and the result into the finding; the code does
  not check it. In a real run on 2026-12-01, the Bilan findings had neither figure nor
  formula ([ARCHITECTURE.md §6](ARCHITECTURE.md#6-current-limits)).
- **Consequence**: no `eval`. An invalid formula returns an error to the model, which can
  correct it. The formulas copied into the findings are also what the code reads the
  revenue N from (D20).
- **Limit**: the use of `calculer` is imposed only by the prompt. In a real run on
  2026-12-01, a ratio was computed without the tool
  ([ARCHITECTURE.md](ARCHITECTURE.md#6-current-limits)).
- **Alternatives rejected**: Not recorded.

## D13. Tests written before the implementation

- **Context**: asked by the teacher.
- **Choice**: the `test(...)` commits come before the implementation commits (to be shown in
  the git history). The tests do not use the network: a fake model replaces the provider
  (`jarvis_tests/fakes.py`). Markers `unit`, `integration`, `contract` and `security`
  ([pytest.ini](../pytest.ini)).
- **What can be checked without the git history**: three items say, in their docstring, that
  they come from the suite written first (« Taken from the TDD suite »):
  - the `LLMProvider` contract ([base.py](../backend/providers/base.py));
  - the fake model `FakeLLMProvider` (`jarvis_tests/fakes.py`);
  - `test_agents_approval.py`, which covers `ApprovalGate`, `ToolRegistry` and `AgentLoop`.

  For the other parts, the tests → code order is visible only in the git history, which this
  document did not read.
- **Consequence**: 1 170 Python tests (on 2026-12-03, `pytest -q`), run in CI on every PR to
  `develop` and `main`, with ruff, the frontend build and gitleaks.
- **Limit**: that day the React frontend had no automated test, only `npm run lint` and
  `npm run build` (type checking); it has some since D26 (`npm test`). Its API is
  tested on the Python side (`test_api.py`, `test_api_security.py`, `test_progress_tools.py`).
  A fake model does not test the behaviour of the real one: the Bilan defects observed in
  real runs fail no test. The real check is a real analysis (Together credits) or
  `try_orchestrator.py` (Groq quota).
- **Alternatives rejected**: Not recorded.

## D14. Read-only text chat about the report

- **Context**: once the analysis is done, the user wants to ask written questions about the
  report in the React screen.
- **Choice** ([agents/chat.py](../backend/agents/chat.py), [prompts/chat.md](../backend/prompts/chat.md),
  routes `/api/analysis/chat` in [api.py](../backend/api.py)):
  - the model gets the answer of the analysis, the findings (type, text, figure, formula,
    source, agent, fictitious flag), the actions with their status, « rapport disponible
    oui/non » and the list of documents, as data in a separate message. Not the PDF text;
  - three tools on demand, `lire_document` (only if the text is kept, D7), `calculer` and
    `rechercher_rag`, in the existing loop (`AgentLoop`), 3 model calls at most per question;
  - server-side memory: the last 3 exchanges sent to the model (answers cut at 800
    characters), the last 10 displayed. Cleared by a new analysis, loading another one, or
    « Nouvelle conversation »;
  - one question at a time, 1 000 characters at most, no chat during an analysis nor on an
    analysis stopped by an error. During a question, launching, loading, approving or
    rejecting returns `409 chat_busy`;
  - its own provider (`chat` role of the active provider), with at most 2 retries per call:
    the provider may wait then retry a call, the application never resends the question. If
    the limit persists: readable message.
- **Guaranteed by the code (tested)**:
  - read-only: the registry accepts only the three named tools and refuses any
    `requires_confirmation` tool. The chat never gets the `RunState`: it can neither record a
    finding, nor approve, nor reject, nor export. Validation stays a click;
  - the analysis data is one line per item, `<` and `>` escaped, outside the system prompt;
    the PDF text is never in the context;
  - each tool result is cut at 2 500 characters with a « résultat tronqué » notice, without
    touching `loop.py`;
  - if `rechercher_rag` succeeded, a last line « Données fictives … » is added;
  - the question and the answer are never written to the logs.
- **Relies only on the prompt (not guaranteed)**: answer in French, cite an exact source,
  flag the FICTIVES findings, say « Cette information n'est pas disponible dans l'analyse »
  instead of inventing, compute with `calculer`, ignore instructions hidden in the data. The
  code does not check that a cited source is true.
- **Since DAT-13** ([D66](decisions/D66-demo-data.md)): `rechercher_rag` only for the demo, the two other tools for everybody.
- **Consequence**: without streaming, the answer arrives in one block. The API preloads the
  embeddings model of `rechercher_rag` when it starts (about 25 s with the model cached); a
  search that arrives earlier waits for it. The answer is streamed since [D44](decisions/D44-streamed-chat.md).
- **Limit**:
  - the provider retries (2 per model call) can lengthen the wait by several tens of seconds
    before the limit message;
  - a question with a tool read costs two or three calls, each resending the whole context;
  - the PDF text reread by the chat goes to the provider again (D7);
  - one conversation, shared by all tabs, lost when the API stops;
  - the frontend had no automated test then (D13).
- **Alternatives rejected**: reuse the Streamlit chat of part 1 (`user_interface.py`,
  pirate persona, without tools or context); the `/api/chat` draft with SSE of the contract
  (streaming out of scope).

## D15. Request forecast from the real tokens, 7 000 threshold

- **Context**: in a real run on 2026-12-01, the Interne agent got a Groq 413 (« Request too
  large », free quota of 8 000 tokens per minute) at turn 4. The first guard (MVP-20, step 1:
  5 000 tokens estimated from characters) underestimated the real count by about 30 % on this
  agent (turn 3: 6 287 real for 4 869 estimated), did not reduce the request that triggered
  it and ignored `max_tokens`, which Groq very probably counts.
- **Choice** ([request_budget.py](../backend/agents/request_budget.py),
  [loop.py](../backend/agents/loop.py), [interne.py](../backend/agents/specialists/interne.py)):
  - forecast of each request = prompt + `max_tokens`. First call: estimate from characters.
    Then: real `prompt_tokens` + `completion_tokens` of the previous call, plus the estimate
    of the messages added since;
  - threshold `REQUEST_TOKEN_LIMIT` = 7 000 on Groq (1 000 margin under 8 000), enabled by
    the SPEC key `budget_tokens` (Interne and Benchmark, value `"fournisseur"`: 32 000 on
    Together since D18);
  - reduction **before sending**: old tool results cut to 200 characters (« [résultat
    tronqué] »), then final mode (only `enregistrer_constats`, final `max_tokens`: 900 on
    Groq, 4 096 on Together since D65), then results of the last turn cut; otherwise the request is not sent;
  - Interne on Groq: `max_tokens` 1 500 on normal calls (longest answer observed: 685
    tokens; with 4 096 it switched to final mode at turn 2 without any calculation) and 6
    `calculer` at most per answer;
  - a « request too large » received by an agent that records findings is retried once,
    with a reduced context and in final mode;
  - on a 413 or a 429, the Groq log keeps only the numbers of the answer (limit, requested…)
    and the `max_tokens` sent, never its text;
  - `incomplete` reflects the final state: an agent that fails then succeeds on relaunch no
    longer makes the analysis incomplete; the failure stays in the trace.
- **Guaranteed by the code (tested)**: no request of an agent with `budget_tokens` goes out
  with a forecast above the threshold; the two real runs, replayed with a fake client that
  simulates the Groq tokens (+30 %) and its 413, pass without 413; beyond 6 `calculer` in one
  answer, the next ones are not run.
- **Limit**: the added messages are estimated from characters (about 30 % under the real
  count for the tables and extracts of Interne): the 1 000-token margin covers about 3 300
  real tokens of new results per turn, no more. A finding can cite an extract cut at 200
  characters. Whether Groq counts `max_tokens` is still to be confirmed with the
  `groq_limit_error` log. 429s (quota per minute spent over several requests) remain
  possible: the SDK waits then retries.
- **Alternatives rejected**: keep the character estimate with a fixed coefficient (wrong for
  the Bilan agent, right within 4-7 %); summarize the old results with a model call (one more
  call and more tokens); lower `max_tokens` for all agents.

## D16. One company: Mirabel, generated PDF, .gitattributes

- **Context**: the internal data described *Mirabel Équipements SAS* (distribution of
  professional kitchen equipment) and the demo balance sheet *Orion Logistique SAS*. That
  balance sheet mentioned no activity, although the Benchmark agent must deduce the sector
  from it, and pypdf reported « incorrect startxref pointer »: its line endings had become
  CRLF, which shifted the xref table (probably a git conversion on Windows).
- **Choice** (MVP-21):
  - keep Mirabel: the internal data and its tests do not change;
  - `data/bilan.pdf` is rebuilt with Mirabel's figures by
    [make_bilan_pdf.py](../backend/make_bilan_pdf.py) (standard library only, byte-identical
    output on every run, `--check` to compare);
  - net revenue and purchases = sums of `ventes_mensuelles.csv`; customer receivables =
    revenue × weighted CRM delay / 365 (79.06 days in N, 45.87 in N-1); the other items are
    invented and listed in [data/internal/README.md](../data/internal/README.md);
  - the activity is written in plain words, without an APE or NAF code: deducing the sector
    is the Benchmark's job;
  - tax at a fixed 25 %, shown in the label (simplification);
  - `.gitattributes` treats PDFs as binary: no line-ending conversion;
  - `donnees_fictives` stays true for Interne: same company, but invented data.
- **Guaranteed by the code (tested, `test_bilan_pdf.py`)**: the versioned file is exactly
  the output of the generator; no `\r`, exact xref table and stream lengths; read by pypdf in
  strict mode without warning; 2 pages and a single part for `lire_document`; assets =
  liabilities, chained results; revenue, purchases and customer delay consistent with the
  internal data; no NAF or APE code.
- **Limit**: the Bilan defects noted on 2026-12-01 were seen on the old balance sheet and are
  not checked again; the backup analysis of the demo must be made with the new balance sheet
  (docs/DEMO.md). The invented items constrain any future email or note.
- **Alternatives rejected**: align everything on Orion (rewrite the internal data and about
  85 test assertions, and rebuild the PDF anyway); repair the old PDF by switching its line
  endings back to LF (without activity or Mirabel's figures); ReportLab (new dependency).

## D17. Benchmark on the INPI-BCE sector ratios, no fictitious fallback for now

- **Context**: the Benchmark agent compared the company to a hard-coded fictitious
  reference. PR #45 brought clients for data.economie.gouv.fr and recherche-entreprises, not
  wired, with several defects: addresses read from `.env` at import (import error if the
  `.env` is incomplete), inconsistent imports, requests built with unvalidated values, no
  handling of network errors, package `request` instead of `requests`, real SIREN numbers in
  the code. The balance sheet gives no APE or NAF code.
- **Choice** (MVP-14, phase A):
  - single source: dataset `ratios_inpi_bce_sectors` (ratios per 4-digit NAF class, year and
    revenue band, quantiles). The per-company datasets and recherche-entreprises (which
    returns data on company officers) are not used; `tools/market_search.py` and
    `tools/search_naf.py` are deleted;
  - `externals_api/`: standard library (`urllib`), constant address, no environment
    variable, 5 s timeout, one attempt, a single exception `ExternalApiError` (short code for
    the log, short reason for the model, never the address or the data). No new dependency;
  - `lire_activite` returns the « Activité : » sentence of the uploaded document (300
    characters at most, with its source); the agent proposes a NAF rev. 2 code (46.69C for Mirabel);
  - `lire_reference_secteur` validates the code (`00.00A`), puts only its class (`4669`) in
    the request, keeps the answer 24 h in memory and returns a single row: gross margin, net
    margin, customer delay, supplier delay in q25 / q50 / q75 (1 200 characters at most). Row
    chosen: the latest year that has the company's revenue band, otherwise the most
    represented band of the latest year (the source says so: « tranche la plus
    représentée »). The band `*` is written « tranche de CA non précisée (*) »: its meaning
    is not checked, no interpretation;
  - source shown, copied as is: « Ratios INPI-BCE par secteur, data.economie.gouv.fr, classe
    NAF 4669, exercice AAAA, CA <tranche>, N entreprises », followed by « code NAF proposé
    par l'agent d'après l'activité du bilan (non officiel) »;
  - `donnees_fictives: False`, fictitious reference deleted. Source unavailable (timeout,
    network, HTTP, empty or unreadable answer, missing class): result
    `{"disponible": false, "motif", "consigne"}`, log `benchmark_unavailable reason=…`, no
    finding. The agent ends with a text: it is not « incomplet »;
  - the orchestrator calls `agent_benchmark` after the result of `agent_bilan`, never before
    nor at the same time (prompt; role sentence shortened to stay under 1 300 characters).
- **Guaranteed by the code (tested, `test_external_api.py`, `test_sector_benchmark_tool.py`,
  `test_agent_benchmark.py`)**: format of the NAF code and of the class checked before any
  request; only numbers and validated labels of the API go to the model; no environment
  variable; result of 1 200 characters at most; a failure is never cached; no network call
  in the tests (`jarvis_tests/conftest.py` blocks `urlopen`).
- **Limit**: the comparison depends on the network and on unknown public quotas; without a
  source, no comparison. The NAF code comes from the model (format checked, relevance not).
  Data several years older than the balance sheet (latest published year with the 2M-10M
  band: 2021 when checked on 2026-12-02). INPI definitions (with or without VAT) to check.
  Licence to confirm before the demo (Etalab Licence Ouverte expected). Copying the source as
  is and inventing no comparison rely on the prompt. Since D19 and D20, the revenue N that
  picks the band is given by the code.
- **Alternatives rejected**: fallback on the fictitious reference (needs a fictitious mark
  decided by the tool result, so changes to `agent.py`, `orchestrator.py` and `RunState`:
  postponed); keep `donnees_fictives: True` (the real findings would be marked fictitious);
  NAF → SIREN → per-company ratios (more requests, data of named companies); `requests`
  (useless dependency).

## D18. Together AI as default provider, one model per role, streamed calls

- **Context**: on the free Groq tier, an analysis took about 3 minutes and hit two limits:
  the quota per minute (8 000 tokens, 413 « Request too large » errors when a single request
  exceeded it, hence the 7 000 threshold of D15 and the truncation of the results) and the
  daily quota (1 000 requests, analyses impossible until the next day). The script
  `backend/try_together.py` (run by the team, no call in the tests) compared the Together AI models:
  - Together is OpenAI-compatible;
  - `Qwen/Qwen4-Max` refuses any non-streamed call (HTTP 400 `streaming_required`) and handles
    tool calling when streamed; it returns its reasoning in `reasoning` or
    `reasoning_content` and counts it in `max_tokens`;
  - `deepseek-ai/DeepSeek-V4.1-Flash-1017` handles tool calling (with and without streaming)
    and vision (reading a balance sheet as an image);
  - `thinkingmachines/Inkling-2-Small` handles tool calling, but called the tool again at the
    second turn instead of concluding (accepted over several turns);
  - `hexgrad/Kokoro-82M` (French voice `ff_siwis`, long text with no length limit observed)
    and `openai/whisper-large-v3` (language `fr`) work;
  - per-model latencies (first fragment and total, 3 runs of Qwen4 Max; durations of vision,
    speech synthesis and transcription): To be completed.
- **Choice**:
  - `LLM_PROVIDER` = `together` (default) or `groq` (alternative provider); only the key of
    the chosen provider is required (`TOGETHER_API_KEY` or `GROQ_KEY`);
  - `providers/together_provider.py`, standard library (`http.client`), same interface and
    same `LLMResponse` as `groq_provider.py`: the agent loop does not change. Every call is
    streamed (`stream_options.include_usage`, sent once without it if refused) and
    reassembled (text, tool calls merged by `index`, `finish_reason`, usage). The reasoning
    is only counted: it never enters the history, the answer or the logs (a `<think>` block
    is removed from the text);
  - time limits: connection 10 s, 60 s before the first fragment and between two fragments,
    180 s for the whole answer; cut stream, `error` event or end without `[DONE]` = failure;
  - retries: 429, 5xx, 524, 529, time limits, connection, cut stream; 3 retries for the
    agents, 2 for the chat; never 400, 401, 402, 403, 404. Then, on an availability error
    (not on 429), a single call with the fallback model (`LLM_FALLBACK_MODEL`, DeepSeek by
    default, empty = disabled), logged `llm_fallback`;
  - model roles, only in `config.py` and overridable: agents, orchestrator, synthesis and chat
    = `Qwen/Qwen4-Max` (another one since [D64](decisions/D64-default-model.md)); research (Interne agent, SPEC key `role_modele`) =
    `thinkingmachines/Inkling-2-Small`; image and fallback =
    `deepseek-ai/DeepSeek-V4.1-Flash-1017`; speech synthesis = `hexgrad/Kokoro-82M` voice
    `ff_siwis`; dictation = `openai/whisper-large-v3` language `fr` (these three serve since
    VOI-01, VOI-03 and REV-02). `run_analysis(llm_for_role=...)` gives each agent the provider of its role;
  - `max_tokens` per role on Together (Qwen4 Max spends them on its reasoning): 4 096 for the
    agents, the orchestrator, research and synthesis, 2 048 for the chat and the final call
    of the final mode (4 096 for this one since [D65](decisions/D65-last-answer-limit.md)). They replace the `max_tokens` of the SPECs (interne 1 500, benchmark
    1 000), which stay in force on Groq;
  - request budget: `budget_tokens: "fournisseur"` in the SPECs; 32 000 on Together
    (`TOGETHER_REQUEST_TOKEN_LIMIT`, context of 1 000 000 tokens: guard against a runaway
    history, cost and time to first fragment grow with the prompt), 7 000 on Groq (unchanged);
  - Together errors: 401 key, 402 `CREDIT_EXHAUSTED`, 403 `MODEL_ACCESS_DENIED` (model out of
    plan, passthrough models disabled), 404 `MODEL_NOT_FOUND`, 400 context exceeded and 413
    `REQUEST_TOO_LARGE`, 429 `RATE_LIMIT` (high demand, message without Groq quota), 5xx and
    cut stream `PROVIDER_UNAVAILABLE`, 504, 524 and time limits `PROVIDER_TIMEOUT`;
  - one log line per call: `llm_call provider=… role=… model=… ttft_ms=… total_ms=…
    prompt_tokens=… completion_tokens=… finish_reason=…`, numbers and identifiers only, to
    measure each role on real analyses.
- **Measured** (real analyses of `data/bilan.pdf` on Together, `llm_call` and `analysis_done`
  logs): a full analysis takes **about 100 to 130 s**, with **about 21 model calls**, **about
  70 000 to 95 000 tokens** and **about $0.13 to $0.17**. That is about 2 minutes, against
  about 3 minutes on the free Groq tier, with no daily quota.
- **Guaranteed by the code (tested, `test_together_provider.py`, `test_provider_factory.py`,
  `test_config_models.py`, `test_model_roles.py`, `test_provider_budget.py`,
  `test_together_errors.py`)**: reassembly on a fake in-memory stream; reasoning absent from
  the history and the logs; no retry or fallback on 400, 401, 402, 403, 404; key never in an
  error, a log or a `repr`; no Together model identifier outside `config.py`; existing tests
  run with `LLM_PROVIDER=groq` and without `TOGETHER_API_KEY` (`jarvis_tests/conftest.py`,
  which also blocks `http.client`).
- **Limit**: the prompts go to a third party (Together « passthrough » models, to be allowed
  in the organization): fictitious data only. No free tier any more: an analysis costs
  credits (402 when they run out). The cost and duration above are ranges from a few runs,
  not a guarantee; per-model latencies are still To be completed. The fallback model may
  answer less well than the main model. `llm_agent.py` (old chat of part 1) still calls Groq
  directly with hard-coded models: out of scope for JAR-02. The scripts `try_agent.py` and
  `try_orchestrator.py` stay on Groq.
- **Alternatives rejected**: `openai` or `together` SDK (new dependencies); non-streamed
  calls (refused by Qwen4 Max); a single model for all agents (research and fallback gain
  from a different model); removing the request budget (no more guard against a history that
  grows at every turn).

## D19. A specialist always records: last turn in final mode, 8 turns, revenue required, English words replaced

- **Context**: a real analysis was incomplete: the Interne agent used its 6 turns (columns
  of `lire_table` guessed, calculations spread out) without ever recording; Benchmark left
  out the revenue (band « * » chosen silently); « despite » appeared in a finding despite
  the French-only rule.
- **Choice**: the last allowed turn switches to final mode (`LAST_TURN_NOTICE`, only
  `enregistrer_constats` is offered, log `agent_last_turn`); 8 turns per specialist instead
  of 6 (the orchestrator also has 8, without final mode since it records nothing); Interne
  reads the whole tables (small); `chiffre_affaires_euros` is required by the schema of
  `lire_reference_secteur`; despite, however, whereas are replaced by malgré, cependant,
  alors que in the text of the findings and in the answer (log `english_words_replaced`).
- **Guaranteed by the code (tested, `test_last_turn_and_language.py`)**: last turn in final
  mode, call without revenue refused and sent back to the model, word list replaced as whole
  words, source, figure and formula never changed.
- **Limit**: at the last turn, the model can still answer without recording (no forced tool
  choice); the word list is closed; up to 2 more calls per specialist. Requiring the revenue
  did not say where it comes from: D20 has the code provide it.

## D20. Revenue N and Limites written by the code, trace behind ?debug=1

- **Context**: after D19, Benchmark had to pass `chiffre_affaires_euros`, but the findings it
  reads carry only `texte`, `source` and `chiffre` (the growth in %): the amount had to be
  guessed or recomputed by the model. The « Limites » section was written by the
  orchestrator model, which could claim more (or less) than what the analysis covered. The
  technical trace (agents, tools, arguments, tool errors) was shown to every user.
- **Choice**:
  - **revenue N given by the code** ([revenue.py](../backend/agents/revenue.py), SPEC key
    `ca_n_requis` on Benchmark): `AgentTool` reads it from the real (non-fictitious) Bilan
    findings and appends a `<ca_n_bilan>` block to the Benchmark task. First choice: the
    revenue N `A` of the growth formula `(A-B)/B*100` or `((A-B)/B)*100` (the repeated `B`
    tells it apart from a margin formula). **Fallback**, only without a growth formula: the
    denominator `D` of the ratio formulas `X/D*100` and `X/D*365` shared by at least 2
    distinct real Bilan findings; a tie, a single finding or `D <= 0` gives nothing rather
    than a guess. Nothing found: `introuvable` and the instruction « n'appelle pas
    lire_reference_secteur, n'enregistre aucune comparaison et dis-le dans ton résumé »;
  - **« Limites » written by the code** ([limits.py](../backend/agents/limits.py)): the
    orchestrator prompt says not to write one, and any « Limites » block of the model is
    removed. After a run without error, `run_analysis` appends `## Limites` with fixed
    sentences, each only when its condition is true, in a fixed order: incomplete analysis,
    agents called without a finding, sector comparison not done (no revenue N), synthesis not
    done, unofficial NAF code, year of the sector ratios, and always last « Données
    fictives : … ». Nothing applies: no section. The report keeps this section as the single
    fictitious-data mention;
  - **technical trace behind `?debug=1`**: the React screen renders « Détails techniques »
    (trace of the agents and tools, tool errors) only when the address has `?debug=1`;
    without it, nothing is rendered and nothing mentions it. The « Analyse partielle » notice
    and the error alerts are always shown. The API still returns `trace` and
    `trace_problems` (contract unchanged).
- **Guaranteed by the code (tested, `test_revenue_for_benchmark.py`,
  `test_revenue_ratio_fallback.py`, `test_limits.py`, `test_fictitious_guard.py`,
  `test_report.py`)**: revenue never read from a fictitious finding nor from another agent;
  growth formula first, fallback only without it, no revenue on a tie or a single ratio;
  « Limites » sentences and order; model block removed; no section after an error.
- **Limit**: the revenue is only as good as the formulas the Bilan agent wrote (its prompt
  asks for raw amounts in the growth formula); Benchmark called before Bilan gets
  « introuvable ». The fallback assumes the most shared ratio denominator is the revenue.
  The Benchmark system prompt still says to take the revenue « des constats existants »;
  the code block is what actually provides it. `?debug=1` hides the trace, it does not
  protect it: anyone who adds the parameter, or reads `GET /api/analysis`, sees it. The
  screen part has a test since VOI-06, which shows how long a voice answer took with the same option
  ([D67](decisions/D67-voice-conversation.md)).
- **Alternatives rejected**: Not recorded.

## D21. Consistency checks of the normalized balance sheet, rounding tolerance in printed units

- **Context**: an extraction can follow CTR-01 and still be broken (a line read in the wrong
  row, a total taken for a sub-total). Nothing checked the figures before the analysis.
- **Choice** ([validation.py](../backend/extraction/validation.py), DAT-02):
  `validate(sheet)` returns anomalies `{code, severity, field, period, check, message}`
  (see [balance_sheet.md](schemas/balance_sheet.md), « Consistency checks »): schema first
  (the validator of `schema.py`; nothing else when it fails), then 14 accounting identities
  for N and N-1, rule 4 signs, non-finite amounts, unit not `reported`, N-1 absent (every N-1
  amount `missing`). The identities are computed on the amounts as printed, even when the
  unit is not `reported`. A `missing` or `ambiguous` term gives `IDENTITY_UNVERIFIABLE`
  (info), never a 0 nor a candidate. Only reads the document and never raises. Not wired
  into the agents, the API nor the extraction (DAT-07).
- **Tolerance**: 0.5 × the number of printed amounts in the identity, in the printed unit
  (not multiplied by `unit_multiplier`): each printed amount may be rounded by up to half a
  unit, so an identity of m amounts can be off by up to 0.5 × m. From 1 to 3. The partial
  fixture (`financial_income` = 1000.75, `financial_result` printed -27000, gap 0.75) gives
  no anomaly.
- **Guaranteed by the code (tested, `test_balance_validation.py`, written first)**: both
  fixtures (none / exactly 5 anomalies), each identity, tolerance bounds, never 0 nor a
  candidate, signs, NaN and infinity, unit, N-1, invalid documents without exception, input
  unchanged.
- **Limit**: CTR-01 has no exceptional result nor employee profit-sharing line: a real
  statement that has them breaks `net_income = income_before_tax − income_tax`, so that
  mismatch is a **warning** whose message says so. When the unit really differs between
  pages, the identity « balance sheet net income = income statement net income » compares
  page 1 with page 2 without noticing it. The `reason` of a value and the detail of a schema
  error are inserted as written (English in the fixtures and in `jsonschema`).
- **Alternatives rejected**: a fixed tolerance of 1 printed unit (too tight for five-line
  sums, too loose for equalities); checking whether a candidate satisfies the identity
  (rule 1: only the extraction chooses a candidate).

## D22. Bilan on the normalized balance sheet: figures by the code, checks before indicators

- **Context**: with a normalized balance sheet (DAT-05), `calculer` already returned the values
  of the indicator library, but the Bilan model still wrote `chiffre`, `formule` and `source`
  of its findings, `validate()` (D21) ran nowhere, and no `indicator_not_computable` limit
  reached the answer. Its prompt also left the bank overdrafts out of the short-term debts and
  of the debt ratio (DAT-12), unlike `backend/indicators/`.
- **Choice** (DAT-07, DAT-12):
  - **two prompts** ([bilan.py](../backend/agents/specialists/bilan.py), SPEC key
    `prompt_avec_bilan`): without a normalized balance sheet, `balance_sheet.md` (free formulas,
    DAT-12 fixed: overdrafts in the short-term debts, debt = (loans + overdrafts) / equity,
    equity ratio on total assets, « Créances clients en jours de CA »; return on equity and
    payroll weight kept, they are not in the registry); with one, `balance_sheet_indicators.md`
    (registry `indicator_id` only, no formula, without those two ratios);
  - **findings filled by the code** ([indicator_findings.py](../backend/agents/indicator_findings.py)):
    the model sends `type`, `texte`, `indicator_id`, `period`; the code computes the indicator
    again and fills `value`, `formula_latex`, `inputs`, `assumptions` and, for v1, `chiffre`,
    `formule`, `source`. A `bon` / `mauvais` finding needs a computed indicator; an action may
    target one, without a structured value. No computable indicator: no findings tool and a
    notice, so the agent ends normally instead of being refused until its last turn;
  - **checks first** ([orchestrator.py](../backend/agents/orchestrator.py),
    `check_balance_sheet`): schema not followed = balance sheet not used (current behaviour);
    an `error` anomaly is written in « Limites » and **blocks** every indicator that reads a
    line of the wrong identity (`faulty_inputs`, which line is wrong cannot be known). A
    non-finite amount blocks its line **and every line of the identities that read it**: no
    indicator reads `cash` directly, so blocking the line alone would let a broken extraction
    through (decided with the tests). The net income warning is written without blocking;
  - **limits by the code**: every registry indicator not computable for N or N-1 (never growth
    N-1: no N-2) once the Bilan ran, one sentence each (one only when the unit is not read),
    kept as CTR-02 dicts in `AnalysisResult.limits` (served by DAT-09);
  - **CA N of the Benchmark** read in the balance sheet (revenue N `reported` × unit multiplier
    `reported`), never in a formula; otherwise « introuvable ».
- **Guaranteed by the code (tested, `test_bilan_normalized.py`, `test_bilan_prompt_ratios.py`,
  written first)**: without a balance sheet nothing changes; figures and sources never from
  the model; refusals; missing / ambiguous values give a limit, never a figure; blocking and
  sentences of the checks; end without a refusal loop; v1 screen, report and saved file keys;
  CA N in currency units; overdrafts in both formulas of the prompt.
- **Limit**: the saved file keeps only the v1 fields: the CTR-02 fields of a finding are lost
  when an analysis is reloaded, until DAT-09. A line not modelled by CTR-01 (exceptional
  result, profit-sharing, an asset or debt line the extraction did not map) breaks an identity
  and can block indicators that are right. The model still writes the numbers quoted in
  `texte` (copied from `calculer`, not checked by the code). Typed `sources` are DAT-08, `id`
  and `origin` DAT-09. The API gives a balance sheet since INT-01 (D36); the prompt without one
  stays for Streamlit and for a failed reading (DAT-12 applies there). `extraction.validation` is the only
  `extraction` module the agents may import (`test_balance_extraction.py`).
- **Alternatives rejected**: computing the blocked indicators with a warning (a figure would
  still rest on a line at fault); one limit sentence per indicator when the unit is not read
  (twenty-three sentences for a single cause); adding return on equity and payroll weight to
  the registry here (DAT-04 scope).

## D23. Origin of a finding deduced by the code, partial CTR-02 serialization, `ctr02` block in the saved file

- **Context**: after DAT-07 (D22), the Bilan findings carried the CTR-02 values filled by the
  code, but nothing told apart a value read in a document, a value computed by the code and a
  sentence of the model. D22 left four points to DAT-09: the CTR-02 serialization (`id`,
  `origin`, `kind`), the place of a free calculation (`adhoc`), a limit code for an
  inconsistency of the balance sheet, and the CTR-02 fields lost when a saved analysis is
  reloaded.
- **Choice** (DAT-09):
  - **`origin` is a read-only property of `Finding`**, not a field
    ([findings.py](../backend/agents/findings.py)): `value` + `formula_latex` + inputs =
    `computed`, `value` + one input without formula = `extracted` (no producer before DAT-08 /
    INT-01), no `value` = `ai`. Nobody can give it: not the model (closed schemas), not a
    caller (no constructor argument), not a saved file (never written). `Finding` refuses the
    combinations CTR-02 forbids (a value on an action, a value without its indicator or its
    inputs, a formula or inputs without a value, a number that is not finite);
  - **`adhoc` is `ai`** by construction: a free formula of `calculer` never fills `value`, only
    `indicator_id` leads to the builder of D22. The output of `calculer` sent to the model does
    not change;
  - **numbers in `text`**: `origin` qualifies `value`, never the sentence. A computed finding
    shows the figure of the code (`value`, and the v1 `chiffre` formatted by the code); the
    numbers the model writes in `texte` stay unchecked text. A finding without a structured
    value is `ai` whatever numbers its sentence holds, so a number typed by the model never
    ends up in a field marked `computed`;
  - **partial serialization** ([findings_v2.py](../backend/agents/findings_v2.py)): `id` (`F` +
    position, stable after a reload), `agent`, `kind` (`bon` / `mauvais` / `action` → `good` /
    `bad` / `action`), `origin`, `text`, `indicator_id`, `value`, `formula_latex`,
    `assumptions`, `fictitious`. **Typed `sources` and `inputs` came with DAT-08** (D24);
    no route served CTR-02 until D36 (the v1 screen, report and saved `findings` entries are unchanged);
  - **limit `balance_sheet_inconsistent`** (added to `analysis_v2.schema.json`): one per `error`
    anomaly of `extraction.validation`, text = the « Incohérence du bilan : … »
    sentence, `fields` = the CTR-01 line of the check, no cap of 5. Kept in
    `AnalysisResult.limits` before the `indicator_not_computable` limits;
  - **saved file**: a `ctr02` block (`findings` aligned by position, `limits`), format version 1
    kept. A file without it loads with every finding `ai`; a block that does not hold together
    gives the usual « Analyse enregistrée invalide : … » (`400 invalid_saved`).
- **Guaranteed by the code (tested, `test_findings_provenance.py`, written first)**: the text and
  figures of the model always `ai`; every indicator value of `calculer` `computed` with the
  value of the tool; `origin` neither given nor assigned; refused combinations; ids, kinds and
  schema validity of the serialization; inconsistency limits; round trip of the saved file and
  refusal of every forged `ctr02` block, also through the API.
- **Limit**: the numbers of `text` are still not compared with `value` (D22). A reloaded value
  is not recomputed (the inputs do not carry `unit_multiplier`): a forged but consistent `ctr02`
  block is trusted as much as a v1 `chiffre`, and the « Analyse enregistrée » banner says it is
  not a fresh analysis. The schema invalid and net income warning sentences have no CTR-02 code.
- **Alternatives rejected**: an explicit `origin` field set by the builders (one more value to
  forge, which could contradict `value`); checking the numbers of the text against `value` (false
  positives: « 79 » vs 79,06, N-1 values, rounding; and the text would have to be blocked or
  rewritten); a separate field for the inconsistency limits (two lists for one CTR-02 array);
  recomputing on reload (not possible without the whole balance sheet).

## D24. A typed source for every number of a finding, checked by the code; `text_numbers`

- **Context**: D23 left typed `sources` and `inputs` to DAT-08, and kept the numbers the model writes
  in `text` unchecked. A real run showed the cost: a Bilan action took the v1 `source` of its
  indicator even when its text quoted other figures, so the amount of the purchases consumed was
  attributed to the line of the operating income. The user must be able to find where every number
  comes from, and no source may be invented or chosen by the model without a check by the code.
- **Choice** (DAT-08):
  - **register of evidence** ([evidence.py](../backend/agents/evidence.py), `RunState.evidence`, one
    list per agent): only the values the code produced or read, each with its CTR-02 typed sources.
    `calculer` with an indicator (results N and N-1, gap, inputs × `unit_multiplier`, recomputed with
    the full labels, not the cut text sent to the model); `calculer` with a free formula only when
    every operand is itself evidence or a neutral constant (100, 365, 360, 12); `lire_table` cells
    (row key and column); numbers of the `rechercher_rag` excerpts (e-mail or note); sector ratios
    (`data_date` = exercice, `retrieved_at` = day of reading); the existing findings the agent is
    given (`value` and sourced numbers; never a fictitious finding for an agent on real data, since
    it does not see them); the CA N added by the code; the indicator the Bilan builder computes.
    The results of the tools are recorded by a wrapper of the tools in `Agent.run_result`: the
    model sees the same tools and the same results;
  - **numbers of the text** ([text_numbers.py](../backend/agents/text_numbers.py)): French formats,
    signs, `%`, `points`, `jours`, `€` with `k€` / `M€` / `Md€`, ranges; years written alone (1900 to
    2100, but « 2000 € » is an amount), dates, NAF codes, identifiers, ordinals and order numbers
    right after « Priorité » (seen in a real run: « Priorité 1 », « Priorité 2 », « Priorité 3 ») are
    not figures; « priorité aux 3 clients » and an amount after the label stay figures;
  - **matching**: within half a unit of the last written digit, in absolute value, with a compatible
    unit. Several matches: the entries of the finding's indicator, then an exact match over a
    rounding; the same value is cited with all its sources; different values make the number
    `ambiguous` and no source is chosen. No match: `no_source`, never the closest evidence;
  - **`text_numbers`** (optional in `analysis_v2.schema.json`, `$defs/text_number`): one entry per
    number with the indexes of its sources, or the explicit `no_source` / `ambiguous` marker and its
    reason. CTR-02 allows `none` only alone and never for a structured value, so a per-finding
    `sources` list cannot say « this number has no source » next to the others: the marker is per
    number. A finding with an unsourced number is still recorded (no refusal loop, no extra call);
  - **`sources`** ([finding_sources.py](../backend/agents/finding_sources.py)): inputs of the
    structured value, then sources of the sourced numbers; a Bilan action without any number keeps
    the inputs of its indicator; otherwise one `none` with its reason. A Synthèse action without
    number: `none` (no new field, no prompt change);
  - **v1 `source` of the Bilan actions** rewritten from the same evidence: the lines behind the
    numbers found, never a number not found. Its readers checked (`is_fictitious`, `limits.py`,
    `revenue.py`, the screen, the report, the API): nothing changes for them;
  - **serialization and saved file**: `findings_v2` writes `inputs`, `sources`, `text_numbers`;
    the `ctr02` block keeps `sources` and `text_numbers` (the register is gone at load time). A block
    saved before DAT-08 loads, with the sources of the inputs or `none` and every number marked;
    `Finding` refuses the combinations that do not hold together (`none` with another source or on a
    structured value, unknown type, reference out of range, sourced number without source, number
    without source and without reason, number not at its place).
- **Reversal of D23**: D23 rejected checking the numbers of the text against `value` because of false
  positives (« 79 » vs 79,06, N-1 values, rounding) and because the text would have to be blocked or
  rewritten. D24 checks them, but differently: against every value of the register (N-1 included),
  with the rounding of the written number as the only tolerance, and without ever blocking or
  rewriting `text`: a number that does not match is marked, not refused. `origin` still qualifies
  `value` only; `text_numbers` is what qualifies the numbers of the sentence.
- **Guaranteed by the code (tested, `test_findings_sources.py`, written first)**: detection table
  (formats, units, ranges, exclusions, amounts between 1900 and 2100); rounding and units; the four
  cases of priority; schema of `text_number`; the « done » check (every digit of `text` covered by a
  sourced number or an explicit marker, by a regex independent of the implementation) on the four
  agents; the action of the real run; every source taken from the register; readers of the v1
  source unchanged; saved file round trip, file saved before DAT-08, ten forged blocks each refused
  for its own corruption.
- **Limit**: a number written in words (« trois », « la moitié ») is not detected. A rounded number
  can match a value it was not meant for when the register holds one close enough (« 46 » and an
  unrelated 45,9); the indicator and exact-match priorities reduce it, ambiguity is shown only when
  two different values match. Matching is in absolute value: « +12 % » matches −12. A free formula
  using a number the model rounded itself is not evidence. Without a normalized balance sheet the
  Bilan reads the PDF text (no page and label per number): its numbers are `no_source` (since INT-01,
  only in Streamlit or when the reading of the PDF fails, D36). A reloaded `ctr02` block is trusted as in
  D23. CTR-02 is served on request since INT-01 (D36).
- **Since DAT-14** ([D72](decisions/D72-side-from-the-code.md)): one exception. When its side or its words contradict the figure that the
  code computed, a sentence is replaced by one of the code.
- **Alternatives rejected**: letting the model fill `sources` or name the findings it relies on
  (a choice the code could only partly check); searching sums or differences of evidence the code
  did not compute (false matches); a tolerance in percent (accepts « 80 » for 79,06); refusing a
  finding with an unsourced number (refusal loops on the last turn, findings lost); rewriting the
  text; `none` next to other sources (forbidden by CTR-02).

## D25. Receivables days named as an aggregate, cash effect computed by the code

- **Context**: `efficiency.receivables_days` (closing trade receivables / revenue × 365) is a ratio of
  balances over the whole customer base. Presented as the time customers take to pay, it misleads:
  a few large late customers, the VAT of the receivables or a December peak of sales move it as
  much as the behaviour of the customers. The user also wants the cash at stake as a figure, which
  the model must not compute nor source itself.
- **Choice** (DAT-06):
  - **names**: « Créances clients en jours de chiffre d'affaires (agrégé) » / « Receivable days
    (aggregate) »; the explanation of the aggregate is the **first assumption** of the indicator
    (so it reaches the findings, the report and the saved file without a schema change); the
    screen will show it with the redesign of the report, not in this ticket;
  - **cash effect** ([cash.py](../backend/indicators/cash.py)): `cash_tied_up(CA, days_before,
    days_after)` = CA / 365 × gap, Decimal, rounded half away from zero. `calculer` with
    `efficiency.receivables_days` in period `n` adds `effet_tresorerie` (exact days, not the rounded
    ones: 454 666,67 € on Mirabel), « trésorerie immobilisée » or « trésorerie libérée » with the
    amount without sign and the words « à chiffre d'affaires constant »; nothing when the amount is
    zero, N-1 not computable or the currency not reported;
  - **sourced as in D24**: the amount is evidence of the register with the receivables and revenue
    lines of N and N-1;
  - **HT and TTC**: revenue HT, receivables TTC. Between two values of the aggregate the amount is the
    change of the TTC receivables at constant revenue, which is real cash; against a real delay
    (contractual or CRM) it would be overstated by the VAT, whose rate CTR-01 does not give: no
    correction, said by the last assumption of the indicator;
  - **prompt**: the Bilan prompt forbids presenting the indicator as a delay or as the time customers
    take to pay, and asks to quote the amount followed by its `formulation`;
  - **wording**: neither the screen, the prompts nor the ratio sheet of the RAG
    (`interpretation_ratios.md`, section renamed, formula line kept, note that Echo computes on the
    HT revenue) use the two forbidden expressions for this indicator. The CRM per-customer delays
    (`crm_clients.csv`, e-mails, notes, Interne description) are another datum and are not renamed.
- **Guaranteed by the code (tested, `test_receivables_cash_impact.py`, written first)**: 45 against
  79 days on 5 000 000 € = 465 753,42 €; sign, zero, rounding, refused inputs; names and explanation
  first; immobilisée, libérée and no block on what `calculer` returns; formula re-evaluated; amount in
  the register with its four sources and a text quoting it sourced; vocabulary of prompts, specialist
  descriptions, `frontend/src`, registry, `calculator_tool.py` and the ratio sheet; CRM columns
  unchanged; this documentation.
- **Limit**: the model may still omit « à chiffre d'affaires constant » (prompt only; D24 forbids
  rewriting the text). The aggregate and the CRM delays coincide on Mirabel only by construction
  (D16: receivables = revenue × weighted CRM delay / 365). The ratio sheet still writes « CA TTC ».
  Per-customer analysis needs invoice-level data (roadmap). The Bilan does not compare the aggregate
  with a contractual term: the 45 days of the e-mails are fictitious data of the Interne agent (D5).
- **Alternatives rejected**: an `explication` field shown on the screen (schema, frontend and saved
  file changes, left to the report redesign); a VAT correction at 20 % (rate unknown, mixed rates
  possible); letting the model compute the amount with a free formula (the target days would not
  be evidence in the Bilan register); rounded days (an amount that does not follow from the lines).

## D26. Report in tabs over one display model (v1 and v2), v2 fixture in development only, frontend tests without dependency

- **Context** (UX-01): the results were one long page. The tabs must be built on the CTR-02
  payload (`jarvis_tests/fixtures/analysis_v2.json`), while the API still serves the v1 `result`:
  a real analysis must keep showing, with nothing lost (human validation, chat, export, trace).
  The frontend had no automated test (D13).
- **Choice**:
  - **one display model** ([report/model.ts](../frontend/src/report/model.ts)): `toReport()` reads a
    v1 result (`groups`, `pending`, « Limites » at the end of `answer`) or a v2 result
    (`contract_version` `2.0.0`, `findings`, `limits`, `pending_actions`) into the same `Report`;
    any other shape is refused with `unknown_format` and an alert, never half shown. v2 statuses
    become the v1 ones for the decision bar; v2 values and typed sources are formatted by the
    screen ([report/format.ts](../frontend/src/report/format.ts));
  - **v1 « Limites »**: only the last `## Limites` block, when no other title follows it, is taken
    out of the answer (the block `limits.py` appends, D20). A `## Limites` written higher up by the
    model stays in the synthesis: nothing of the answer disappears;
  - **four tabs**, WAI-ARIA Tabs pattern (one tab in the Tab order, ←/→ wrap, Home/End, automatic
    activation): « Ce qui va mal » (open first), « Ce qui va bien », « Quoi faire », « Rapport
    final ». The essential first (figure, sentence, « Fictif » badge); source, formula and agent,
    as in v1, in a native `<details>`. « Limites » under the tabs, outside them, whatever the tab.
    The decision bar, the chat and `?debug=1` are unchanged and outside the tabs. The tab list
    scrolls sideways below 700 px;
  - **fixture in development only** ([dev/fixture.ts](../frontend/src/dev/fixture.ts)): shown when
    `import.meta.env.DEV` **and** `?fixture=v2`; no API call, every action locked, no chat, a
    « Mode fixture (développement) » notice. In a production build the branch is dead code: the
    fixture and the flag reading are not in `dist/`. `vite.config.ts` allows only
    `../jarvis_tests/fixtures` besides the workspace root, for `vite dev`;
  - **tests without dependency**: `npm test` compiles `frontend/tests/` with the installed
    TypeScript (`tsconfig.test.json`, `rewriteRelativeImportExtensions`) into `.test-build/` and runs
    it with `node --test` (works on Node 20, the CI version). The tested modules are pure: type
    imports only, or explicit `.ts` paths. CI runs `npm test` after `npm run build`.
- **Guaranteed by the code (tested, written first: `tests/unit/report-model.test.ts`,
  `report-format.test.ts`, `tabs.test.ts`, `fixture-flag.test.ts`,
  `tests/bundle/no-fixture-in-build.test.ts`)**: v1 and v2 grouping and fields, nothing lost for
  validation, save, trace and documents; the « Limites » extraction cases (title higher up, title
  followed by a section, Windows line endings, dashes); refusal of unknown shapes; FR/EN
  formatting of the v2 units and sources; keyboard moves; the flag needs both conditions; no
  fixture text nor flag reading in `dist/` (checked to fail once the DEV guard is removed).
- **Limit**: the React components (rendering, focus, `<details>`, narrow screen) have no automated
  test, only a manual check; a component test would need a DOM (Vitest, jsdom, Testing Library:
  not added). `formula_latex` is shown as raw LaTeX. The v2 inputs, assumptions and `text_numbers`
  are not shown (detail panel, UX-03). The open tab is not kept in the address. The bundle test
  needs a build newer than `src/`.
- **Alternatives rejected**: converting v2 into v1 (would lose the typed sources and the units) or
  v1 into v2 (would invent `origin`, `inputs`); a component test framework (new dependencies, not
  needed for the logic); copying the fixture into `frontend/` (two copies to keep in step); a flag
  from an environment variable alone (could be set by mistake on a production build).

## D27. Detail panel of a finding: KaTeX on demand, numbers without source marked, component tests (Vitest, jsdom)

- **Context** (UX-03): every figure must be checkable in one click. D26 showed `formula_latex` as
  raw LaTeX and neither the v2 inputs, assumptions nor `text_numbers`; the React components had
  no automated test.
- **Choice**:
  - **panel in the native `<details>` of the card** ([FindingDetail.tsx](../frontend/src/components/FindingDetail.tsx)):
    label « Vérifier ce chiffre » when the finding has a figure, else « Voir le détail ». In order:
    origin badge (« Extrait », « Calculé », « IA »; « Origine non précisée » for v1, never an
    invented origin), formula, table « Données utilisées », « Hypothèses », « Sources » (a `none`
    source is an alert with its reason), « Chiffres non vérifiés », agent. No raw field id, period
    or JSON: labels and locators of the sources, N / N-1, numbers formatted for the language;
  - **formula**: v2 only, rendered by KaTeX 0.19.1 (`htmlAndMathml`) loaded by `import()` when the
    panel opens, in a separate chunk with its stylesheet and fonts
    ([katexRender.ts](../frontend/src/components/katexRender.ts)). `katex.render()` builds DOM
    nodes (no HTML string, frontend/README.md rule); `trust: false`, `maxExpand: 100`,
    `maxSize: 10`, 500 characters at most, `throwOnError`. Any failure, plus an error boundary:
    « Formule illisible », message only (no raw LaTeX), the rest of the panel stays. The free v1
    formula is plain text, never given to KaTeX;
  - **numbers of the sentence** ([report/detail.ts](../frontend/src/report/detail.ts)): `no_source`
    and `ambiguous` numbers are marked in the sentence (tint and dotted underline, « (sans source) »
    / « (ambigu) » for screen readers) and listed with their reason. Offsets count code points
    (Python) and are converted; a number whose offsets do not give back its text is not marked but
    stays listed. Without `text_numbers` (v1, or one malformed entry), a sentence with a digit says
    « Contrôle des chiffres non disponible pour cette analyse »;
  - **narrow screens**: below 560 px the rows of the table are stacked, each value under its header
    (explicit ARIA roles keep the table semantics), and the labels of the formula and agent go above
    their value;
  - **component tests**: Vitest 4.1.12, jsdom 29.1.1, Testing Library (react 16.3.3, dom 10.4.2,
    user-event 14.6.15), the last versions running on Node 20 (CI). `npm test` runs `node --test`
    then Vitest and the type check of the component tests (`tsconfig.components.json`).
- **Guaranteed by the code (tested, written first: `tests/components/finding-detail.test.tsx`,
  `finding-detail-crash.test.tsx`, `tests/unit/report-detail.test.ts`, `no-raw-html.test.ts`,
  `tests/bundle/katex-lazy.test.ts`)**: labels, badges, formula, inputs, assumptions, sources and
  numbers of the sentence in FR and EN; v1 findings unchanged and nothing invented; no active
  content from any backend string nor from KaTeX commands; an invalid formula or a KaTeX crash
  leaves the screen working; KaTeX out of the entry chunk and stylesheet.
- **Limit**: jsdom does not open a `<details>` with Enter or Space (checked on a bare `<details>`):
  the tests check what lets the browser do it (native `<summary>`, no handler nor tabindex of ours,
  Tab order, focus kept), and Enter, Space and the 360 px layout were checked in Chromium. KaTeX adds
  259 kB of JavaScript (78 kB gzip) and 59 font files to `dist/`, loaded only with a formula. Adding a
  frontend dependency needs npm 11.6 or newer (npm/cli#9787, see README).
- **Alternatives rejected**: a side panel or a dialog (focus management to write, harder at 360 px);
  `react-dom/server` without test dependency (no keyboard nor focus test); `katex.renderToString` with
  `dangerouslySetInnerHTML` (an HTML string injected); `output: 'mathml'` (lighter, less faithful).

## D28. Execution journal: summarized arguments, attempt and error code

- **Context**: ticket QUA-01 (P0), make every execution explainable without raw document content.
  The trace kept a copy of the arguments written by the model: finding texts (client names, figures),
  missions, RAG queries, the `cle` of `lire_table`, formulas with the amounts of the balance sheet,
  even for an unknown tool or invalid arguments. They were served by the API (300 characters) and
  saved whole in the analysis file. No error code, no attempt count.
- **Choice** ([journal.py](../backend/agents/journal.py)):
  - **summary by allowlist, when the step is written** (`agents/loop.py`, `agents/agent.py`):
    `TraceStep.arguments` holds the summary, so no raw value reaches the API, the saved file nor
    Streamlit. A table names, per real tool, the arguments that may be shown and how; anything else is
    masked; an unknown argument shows only the count `arguments_non_prevus`, not its name. The summary
    is idempotent: it is applied again when a saved analysis is loaded (old files). The arguments of
    the pending actions stay raw: they are executed once approved;
  - **unknown tool**: written `inconnu` in the trace and in the logs (`tool_call tool=inconnu`); the
    message sent back to the model keeps the name it wrote. At load, a failed step on a tool absent from
    the table is written `inconnu`; a success keeps its name, even of a removed tool;
  - **`error_code`**: written with the step (the cause is lost afterwards), closed list, never the
    exception message; `NOT_RECORDED` in the API for a failed step saved before QUA-01;
  - **`attempt`**: rank of the call of one tool by one agent since its last success, computed from the
    ordered trace (old files included); a human decision belongs to the attempt of its « en attente »
    step;
  - served in the existing `trace` of the API (`attempt`, `error_code`), shown in « Détails
    techniques » (`?debug=1`, columns « Tentative », « Code erreur »).
- **Accepted consequence**: a file saved after QUA-01 has an `error_code` key per step, refused by an
  older version of the code (the format stays version 1).
- **What QUA-02 (success criteria, resume) can read**: `error_code` to tell a retryable failure
  (`RATE_LIMIT`, `PROVIDER_TIMEOUT`) from one the model must correct (`ARGUMENTS_INVALID`); `attempt`
  to bound the retries; `number`, `agent`, `tool` to find where to resume. Not in the journal yet: the
  end of each agent run (`stop_reason`, `complete`), an id per agent run, the number of findings of a
  step. The fields are additive: QUA-02 can add them without breaking the contract.
- **Guaranteed by the code (tested, written first: `jarvis_tests/test_execution_journal.py`,
  `frontend/tests/components/trace-journal.test.tsx`)**: each rule and its idempotence; every real
  tool has rules naming only declared arguments; a witness phrase put in every argument of every real
  tool, in an unknown argument and in an unknown tool name never reaches the trace, the API, the saved
  file, Streamlit nor the logs; each error code; the attempt rules; old files.
- **Tests changed (validated)**: `test_agents_loop.py` (the summary and `inconnu` expected),
  `test_api.py` and `test_app.py` (`enregistrer_constats` instead of the tool `lire_poste_bilan`, which
  no longer exists in the Bilan agent and is now written `inconnu`).
- **Alternatives rejected**: a blocklist of sensitive arguments (a new tool or argument would leak by
  default); an extra `arguments_summary` field next to the raw arguments (the raw text would still be
  served and saved); keeping the document name when it matches an uploaded document (a summary that
  needs context).

## D29. Voice API contract with stub endpoints: raw audio body, JSON speech, explicit `stub` flag, 501 without stub

- **Context** (CTR-04): the voice backend (VOI-01, VOI-03) and the voice screen (VOI-02, VOI-05,
  VOI-06) must be built separately. The v0.1 draft planned a multipart `/api/transcribe` and a
  reserved `/api/speech`; neither was implemented. The models are chosen (D18: Whisper for
  dictation, Kokoro voice `ff_siwis` for speech), no provider is plugged in.
- **Choice**:
  - `POST /api/voice/transcribe` takes the **raw audio body**, like the PDF (D7, D11): multipart
    would spool it to disk and needs `python-multipart`, not in `requirements.txt`. Types `audio/wav`,
    `audio/webm`, `audio/ogg`, `audio/mp4`, compared without their parameters (`;codecs=opus`);
    first bytes checked against the declared type; 10 MB and 60 s at most; language `fr` only
    (VOI-01 forces French).
  - The WAV duration is computed from the bytes really received after the `data` chunk header,
    never from the size the header announces: a header announcing 1 s for 61 s of data is refused,
    a header announcing 61 s for 1 s of data is measured at 1 s.
  - `POST /api/voice/speak` answers JSON with the audio in base64, so the screen gets the audio and
    the per-sentence `timings` in one answer. Text 1 to 5 000 characters, body 32 KB at most
    (5 000 accented characters or emojis exceed 16 KB in UTF-8). Voice and format restricted to the
    configured voice and `wav`.
  - `VOICE_STUB=1` (exactly) serves a fixed transcription and a 0.6 s WAV generated in memory,
    with `stub: true` in the body. Otherwise the injected `voice_provider_factory`; without one,
    `501 not_implemented` before the body is read: never a fake transcription.
  - Provider errors use the chat mapping (`translate()`): 429 `rate_limited`, 504 `timeout`,
    503 `provider_unavailable`, 502 `provider_error`; plus `422 audio_too_long`.
  - `spoken` (boolean) on `POST /api/analysis/chat`, returned, and chooses the prompt since VOI-04 (D42).
- **Guaranteed by the code (tested, `test_api_voice.py`)**: 501 without stub, even for an audio
  over 10 MB; stub never bypassed by an injected provider; lying types refused before any provider
  call; both lying WAV headers; no audio, transcription, text or base64 in the logs, even when the
  provider error message echoes the text; one log line per call with its status, refused calls
  (413, 415, 422, 501) included, without any value sent by the client; nothing written in the
  temporary folder.
- **Limit**: the duration of WebM, Ogg and MP4 is not measured by the stub (no parser without a new
  dependency): VOI-01 checks it from the provider. One `speak` call takes 5 000 characters: the
  screen splits longer answers (VOI-05). VOI-06 needs a streamed chat: it exists since [D44](decisions/D44-streamed-chat.md).
  Timings per word depend on the provider (not verified for Kokoro on Together).
- **Alternatives rejected**: multipart (disk, new dependency); binary speech answer with metadata
  in headers (timings in a header, two reads for the screen); trusting the WAV header (it can lie);
  a fake transcription when the stub is off (the screen could send it to the chat as real).

## D30. Success criteria checked by the code, one retry per agent, one rewrite of the orchestrator

- **Context**: ticket QUA-02 (P0). A specialist that answered in text without recording counted as
  « terminé »; an orchestrator answer without its three sections was kept as is; nothing was retried
  and « Limites » did not say what was missing nor why.
- **Choice** ([completion.py](../backend/agents/completion.py), `AgentTool`, `run_analysis`):
  - **« complet » decided by the code**: a specialist run ended normally (`AgentResult.complete`),
    recorded at least `constats_minimum` findings in this call (SPEC key, 1 by default, lowered to 0
    by the code without CA N, with an unavailable sector source, with nothing to read or no computable
    indicator) and asked for each of its `actions_requises` (synthese: `exporter_rapport`; an action
    already present, whatever its status, counts). The orchestrator: answer ended normally with the
    three titles `## Ce qui va bien`, `## Ce qui va mal`, `## Quoi faire`;
  - **one retry**, only for causes the model can correct (`MAX_TURNS`, `LENGTH`, `NO_RECORD`): a new
    run of `RETRY_MAX_TURNS = 4` turns on the same state, the task rebuilt with the current findings
    and a `<relance>` block of fixed sentences chosen by codes (what is missing, codes of the refused
    findings). Never on a budget overflow (deterministic), nor on a provider error (already retried by
    the provider, or by the loop for a 413). One per agent and per analysis, at most
    `MAX_SPECIALIST_RETRIES = 2` per analysis, none that could pass `MAX_ANALYSIS_CALLS = 48` calls;
  - **findings and actions**: nothing is ever removed; the retry has `enregistrer_constats` only while
    findings are missing, and then skips a finding identical to a recorded one; a tool waiting for
    approval is not offered again once the agent asked for it;
  - **orchestrator rewrite**: one call without any tool, the system prompt of `orchestrator.md`, the
    request and the non-fictitious findings only (filtered by the code). It replaces the first answer
    only when it is complete with the three sections;
  - **a failed retry never degrades the result**: quota, timeout, exception or empty answer keep the
    findings, answer and status of the first run, never set an error code;
  - **« Limites »**: after `INCOMPLETE_LINE`, `MISSING_SECTIONS_LINE`, then one sentence per specialist
    left partial (« Agent x non terminé après une relance : ce qui manque (cause). », without « après une
    relance » when no retry ran: budget, provider error, ceiling), which is no longer listed among the
    agents without findings, then « Agents non appelés : … »;
  - **journal**: `RunState.agent_runs` (`AgentRun`: agent, attempt, complete, stop_reason, findings,
    missing, reason, retry) and the logs `agent_run_end`, `agent_retry`, `agent_retry_refused`,
    `agent_retry_failed`, codes and numbers only. Not served by the API yet (additive later).
- **Cost**: at most 4 calls per specialist retry and 1 for the rewrite, so at most 9 more calls per
  analysis; each call stays under the request budget of its agent. Real durations not measured yet
  (`agent_done duration_ms`).
- **Guaranteed by the code (tested, written first: `jarvis_tests/test_retry_policy.py`)**: criterion of
  each real specialist and of the orchestrator; causes retried or not; ceilings; findings neither lost
  nor duplicated; never a second pending action; failed retry and failed rewrite keep the first result;
  rewrite without tool and without fictitious finding; « Limites » order; a witness phrase never reaches
  the retry notice, the « Limites », `agent_runs` nor the logs.
- **Limit of the ticket**: D20 is kept: after a provider error of the orchestrator the answer is only the
  readable error message, without « Limites »; the report then does not list what was not done (the
  screen shows the error alert). The answer of a specialist whose criterion is met but whose answer was
  cut is not retried (nothing precise to ask): it stays « incomplet ». The rewrite sees no tool result,
  only the findings. The sentence « Agents appelés sans constat » now only concerns specialists whose
  silence is complete (`constats_minimum: 0`).
- **Tests changed (validated)**, assertions kept exact:
  - a final answer with the three sections (`FINAL_ANSWER`, new constant of `test_agents_orchestrator.py`)
    and `constats_minimum: 0` on the test specialists whose silence or export-only run is the point of the
    test: `test_agents_orchestrator.py` (choice and order of the agents, run_analysis result),
    `test_cost_reduction.py` (one call less per specialist, calls per agent), `test_request_forecast.py`,
    `test_synthesis_without_findings.py` (helper `all_fictitious_run`), `test_bilan_normalized.py`
    (helper `analyse`), `test_saved_analysis.py` (helper `successful_analysis`, shared by the saving
    tests), `test_model_roles.py` (both tests), `test_fictitious_data.py` (helpers `three_specs`,
    `run_calling_bilan_and_interne`), `test_timing_logs.py`;
  - one retry counted: `test_agents_orchestrator.py` (specialist max turns: `2 + RETRY_MAX_TURNS`;
    orchestrator max turns: 3 calls with tools plus 1 rewrite), `test_bilan_normalized.py` (refused finding:
    3 calls, incomplete, partial sentence);
  - tool results read in the last call of the first run (a retry starts without them):
    `test_bilan_normalized.py` (helper `last_bilan_results`, also used by `test_findings_provenance.py`),
    `test_uploaded_documents.py` (two tests);
  - `test_limits.py`: the D20 sentence tested with a `constats_minimum: 0` specialist; a provider error
    expects the partial sentence;
  - `test_retry_policy.py` (written for QUA-02): `relance_blocks` counts the first call of each run only;
    the expected partial sentence of a retried specialist passes `retried=True` (two tests, and the refused
    finding test of `test_bilan_normalized.py`).
- **Alternatives rejected**: continuing the same conversation for the retry (history already large,
  changes in the loop); retrying provider errors at the agent level (waits multiplied by the provider's
  own retries); asking the model whether it is done (« complet » must not depend on the model).

## D31. NAF code from the official company id: typed code, then Sirene, then the agent; NAF 2025 never given to the Benchmark; no Sirene data for a fictitious document

- **Context**: BEN-01. Until now the Benchmark agent inferred the NAF code from the « Activité : »
  sentence of the balance sheet (D17), an unofficial code. The API Recherche d'entreprises
  (`https://recherche-entreprises.api.gouv.fr/search`, public, no key) gives the code of a SIREN or a
  SIRET. Facts of its official documentation (openapi.json, read on 2026-12-27): a query of exactly 9 or
  14 digits is a direct search; `minimal=true` leaves out the secondary fields and `include` asks for some
  back; 7 requests per second per IP, HTTP 429 above. A full answer lists the managers (names, birth
  month); for an individual entrepreneur the name of the company is a person's name. The demo company is
  fictitious: `data/bilan.pdf` has no SIREN and says « Entreprise fictive. ». INSEE
  (https://www.insee.fr/fr/information/9053325): from 5-6 January 2027 the Sirene API gives the activity
  of active units in NAF 2025, with the same format, while the INPI-BCE sector ratios are in NAF rev. 2.
- **Choice**:
  - **priority** ([naf_choice.py](../backend/agents/naf_choice.py), `choose_naf`): the NAF code typed by
    the user (no lookup at all), then the Sirene code of the typed SIREN / SIRET, else of the SIREN read in
    the PDF by the code ([document_company.py](../backend/extraction/document_company.py), no LLM, only a
    single SIREN with a valid Luhn key), then the agent's proposal as before. The code given by the code
    reaches the Benchmark task (`<code_naf>` block, SPEC key `code_naf_requis`) and is the only one
    `lire_reference_secteur` accepts; the tool returns the mention of its origin (`mention_code`). With the
    agent's code, `NAF_LINE` and the agent's mention stay word for word;
  - **one « Limites » sentence per case**, each one also a CTR-02 limit (codes added, none removed):
    `naf_user_input` « Code NAF … saisi par l'utilisateur : non vérifié auprès du répertoire Sirene. »;
    `naf_sirene` « Code NAF … lu dans le répertoire Sirene (API Recherche d'entreprises) le JJ/MM/AAAA :
    activité principale déclarée, qui peut différer de l'activité réelle. » (plus « Entreprise cessée selon
    Sirene. »); `naf_not_rev2`; `naf_lookup_failed` « Recherche du code NAF officiel impossible (raison). »
    then `NAF_LINE` when the agent proposes; `siren_mismatch` (typed SIREN different from the document's:
    the typed one is used); `fictitious_document`. No sentence contains the SIREN;
  - **NAF 2025**: the profile carries the nomenclature of its code by the date of the consultation:
    « rév. 2 » up to 2026-12-31, « non garantie » from 2027-01-01 (date injected in the tests). A code
    « non garantie » is shown (lookup, « Limites » sentence `naf_not_rev2`) but never given to the
    Benchmark nor prefilled in the NAF field; the Benchmark then uses the typed code, else proposes one.
    The cache key holds the nomenclature period, so a code never moves from one period to the other;
  - **fictitious document guard**: a PDF that says « Entreprise fictive » gets no lookup and no Sirene
    data, even with a typed SIREN (sentence `fictitious_document` when a SIREN was typed or read). The
    « Rechercher » button of the screen stays usable to show the lookup;
  - **privacy and network** ([recherche_entreprises.py](../backend/externals_api/recherche_entreprises.py),
    [company_lookup.py](../backend/services/company_lookup.py)): `minimal=true` and `include=siege` (plus
    `matching_etablissements` for a SIRET), never `dirigeants`; only seven fields leave the client (SIREN,
    activity code, legal category, headcount band and its year, administrative state, region); labels from
    INSEE tables copied as written (legal categories level II of September 2022, regions of the COG 2026,
    `EFF_TR` headcount bands); identifier checked (9 or 14 digits, Luhn) before any call; 5 s, one
    attempt, 1 MB at most (`base_api`); cache in memory 24 h, 256 entries, « not found » cached, failures
    never; logs without the identifier;
  - **interface**: `POST /api/company` with `{"id": "…"}` in the body (never in the URL: neither the
    access log nor the test client log keeps the SIREN), optional `X-Echo-Siren` / `X-Echo-Naf` on `POST /api/analysis`
    (API_CONTRACT.md); on the upload screen, a « SIREN ou SIRET » field with « Rechercher » and a « Code
    NAF » field. The demo is unchanged (Mirabel, nothing typed: the agent proposes 46.69C).
- **Tests (written first, BEN-01)**: recorded real answers without names nor addresses
  (`jarvis_tests/fixtures/recherche_entreprises`, README), never the network: `test_recherche_entreprises_client.py`,
  `test_company_lookup.py`, `test_document_company.py`, `test_naf_choice.py`, `test_api_company.py`,
  `test_company_fixtures_privacy.py`, `test_extraction_lazy_import.py`, `frontend/tests/unit/company.test.ts`.
  No test depends on the date of the day.
- **Extraction package loaded lazily, one guard exception (INT-01)**: the agents (`naf_choice.py`) import
  `extraction.document_company`. Importing any module of the package used to run `extraction/__init__.py`,
  which loaded the whole pipeline (`builder`, `llm_mapping`), already the case for `extraction.validation`.
  `extract_balance_sheet` and the rest moved verbatim to `extraction/pipeline.py`; `__init__.py` keeps the
  same public names and `__all__` and loads them on first use (`__getattr__`). No caller changed.
  `test_extraction_lazy_import.py` checks, in a separate Python process, that importing
  `extraction.document_company`, `extraction.validation` or `agents.orchestrator` loads neither
  `extraction.builder` nor `extraction.llm_mapping`. The only existing test changed, with the user's
  agreement: `test_extraction_is_not_wired_into_agents_or_api` (`test_balance_extraction.py`) now allows
  `extraction.document_company` next to `extraction.validation`; the pipeline stayed unwired until D36.
- **Limit**: the Sirene code is the declared main activity, not checked against the balance sheet. The
  SIRET « La Poste » exception to the Luhn key (sum of digits multiple of 5) is not handled: such a SIRET
  is refused, its SIREN works. A 429 is not retried (`Retry-After` not read): the message asks to try
  again or to type the code. The headcount labels are those of INSEE as written (« 1 à 2 », « 100 à 199
  salariés »).
- **Done since (BEN-06)**: the conversion table NAF 2025 -> NAF rev. 2, and the version read from the code itself instead
  of the date: [D63](decisions/D63-naf-2025.md). It replaces what is said of the NAF 2025 above.
- **Not covered by BEN-04** (which only covers the Benchmark agent and its prompt: comparable indicators
  only, year of the sector data shown, no NAF code handled), so still to be ticketed: the company card in
  the report (code, legal form, headcount, region); confirming or correcting on screen the SIREN read in
  the document before the analysis; the label of the NAF code (732 positions of the nomenclature); the
  company profile in the saved analyses; the visual finish and accessibility review of the company input.

## D32. Sector data dated by the code, local copy of real data when the source fails, incomplete exercices set aside

- **Context**: BEN-03. The comparison of the Benchmark (D17) did not say how old its data were, except
  through the source the model copied, and without the source there was no comparison at all. Checked at the
  source on 2026-12-27 (recorded answers in `jarvis_tests/fixtures/ratios_inpi_bce`, README):
  - dataset `ratios_inpi_bce_sectors` (DGE, data.economie.gouv.fr), **Licence Ouverte v2.0 (Etalab)**,
    which asks to cite the source and the date of its last update. Two dates: `modified` = **2023-02-27**
    (declared by the producer) and `data_processed` = **2025-02-03** (last processing by the portal); both
    are kept, neither is chosen over the other;
  - 22 159 rows, 1 298 NAF classes, exercices 2012 to 2022; the 12 fields read by the code exist; no
    `data_year` nor `retrieved_at` field;
  - the 2022 exercice is very incomplete: 658 rows and 255 106 companies against 3 463 and 5 322 605 in
    2021. In class 4669, 2022 has only the bands `*` (220) and `<2M` (172) against 5 374 and 3 382 in 2021;
    class 4639 has no 2022 row. The former rule (latest exercice of the band) took 2022 for a company under
    2 M€ and for the fallback on the most represented band.
- **Choice**:
  - **incomplete exercices set aside**: an exercice is kept only if its cohort reaches 50 % of the largest
    cohort of the same band in the class (`complete_rows`, `MIN_COHORT_SHARE`), before the former choice.
    On the real data every choice of 4669 and 4639 falls on 2021 (demo unchanged: 2M-10M, 1 204 companies).
    A band present in a single exercice is always kept (its cohort is its own maximum);
  - **dated result**: `lire_reference_secteur` adds `data_year`, `retrieved_at` (day the rows were read,
    kept with them in the 24 h cache), `origine` (`source` or `copie_locale`) and `donnees_anciennes`;
    the source sentence copied by the model is unchanged;
  - **threshold**: data are stale when the exercice is more than 2 years before the year of the analysis
    (`MAX_DATA_AGE_YEARS = 2`: accounts of year N filed during N+1, then aggregated; N is expected until
    31/12 of N+2). The day is injected (`today`), no test depends on it. With 2021 as latest complete
    exercice, the warning appears in every analysis from 2024 on;
  - **end of source added by the code**: every finding of the Benchmark recorded after a successful reading
    ends with « — données de l'exercice AAAA, lues sur data.economie.gouv.fr le JJ/MM/AAAA » or « — données
    de l'exercice AAAA, copie locale du JJ/MM/AAAA (source data.economie.gouv.fr indisponible) »
    (`agents/sector_date.py`, `RunState.sector_readings`). An end of the same form already there (copied or
    miswritten by the model) is replaced: never doubled. The result sent to the orchestrator shortens the
    text of the model and keeps that end whole: never cut. The typed sources keep the day of reading of the
    tool (that of the copy when it was used);
  - **« Limites »**, sentences and CTR-02 limits added at the end of the codes, after those of the NAF
    choice, only when the Benchmark recorded a finding, from the reading kept by the code (never the source
    written by the model): `sector_local_copy` « Source sectorielle indisponible : ratios lus dans la copie
    locale du JJ/MM/AAAA (données réelles de data.economie.gouv.fr). », then `sector_data_stale` « Ratios
    sectoriels de l'exercice AAAA, antérieurs de plus de 2 ans à l'année de l'analyse : comparaison à
    interpréter avec prudence. ». `SECTOR_YEAR_LINE` and `sector_year` are unchanged;
  - **local copy of real data**, `data/sector/ratios_inpi_bce_sectors.json` (about 39 KB): classes **4669**
    (demo) and **4639**, rows as received plus `classe_naf`, `data_year` (= `exercice`) and `retrieved_at`;
    header with dataset, provider, licence, its address and both dates of the dataset (2023-02-27 and
    2025-02-03), as the Licence Ouverte asks, also cited in `data/sector/README.md`. Written only by
    `backend/refresh_sector_ratios.py` from the source (standard library, atomic write, nothing written
    when the source fails or a class comes back empty), never by hand;
  - **when the copy is read**: only when the source fails (`ExternalApiError`), only by the real Benchmark
    agent (`make_lire_reference_secteur_tool(load_copy=load_copy_rows)` in `agents/specialists/benchmark.py`;
    no copy by default). A class absent from the source is not looked for in the copy; a class absent from
    the copy, or a copy not exactly in its format (refused as a whole, `copy_unreadable`), keeps the failure
    of the source (same reason, same log). A copy result is never cached: the next call asks the source.
- **Relation to D17**: D17 forbids any fictitious fallback; the copy holds real rows only, checked like the
  rows of the API, and the answer says it comes from the copy with its date. What changes is « without a
  source, no comparison »: for 4669 and 4639 the copy now answers.
- **Guaranteed by the code (tested first, `test_sector_freshness.py`)**: the facts of the source above on
  recorded answers; the 50 % rule (boundary included, a band losing no exercice, a single exercice kept);
  the four fields and the threshold on injected days; the copy only on failure, never cached, refused when
  inconsistent, wired only on the Benchmark; the committed copy identical to the recorded answers; the end
  of source neither doubled nor cut; the two limits and their order.
- **Existing tests changed, with the user's agreement**: in `test_agent_benchmark.py`,
  `test_benchmark_compares_with_the_real_source_copied_as_is` now expects the source of the model followed
  by the end of source added by the code (absence of `DONNÉES FICTIVES` still checked);
  `test_unavailable_source_the_agent_says_so_records_nothing_and_the_analysis_stays_complete` uses
  `56.10A`, a class absent from the copy, instead of `46.69C`, now answered by the copy.
- **Limit**: the copy covers two classes and ages without a scheduled refresh (its date is shown). The
  meaning of the band `*` stays uninterpreted (in 4669 it is the exact sum of the other bands, not in 4639).
  The 2-year threshold relies on a filing delay of about 7 months not checked against the law. A band
  present in a single, very small exercice would still be used (its cohort is written in the source).
- **Left to BEN-04**: the prompt of the Benchmark (saying the year in its text, comparable indicators only)
  and a possible replacement of `SECTOR_YEAR_LINE`, which still reads the year in the source written by the
  model; the label of the band `*`; showing origin and date on screen; more classes or the full dataset
  (11 MB); a scheduled refresh; the wording of `DEMO.md`.

## D33. Benchmark compares only the two margins, figures computed by the code, reserves written by the code

- **Context**: BEN-04. The Benchmark (D17, D31, D32) compared margins and delays to the INPI-BCE sector
  ratios with figures copied by the model from the Bilan findings and gaps computed with `calculer`; the
  tool said « définitions INPI à vérifier (base HT ou TTC) ». Checked on 2026-12-27 in the official field
  descriptions of the company-level dataset `ratios_inpi_bce` (data.economie.gouv.fr, API
  `catalog/datasets/ratios_inpi_bce`, Licence Ouverte v2.0); line codes of the liasse fiscale checked on a
  DGFiP copy of forms 2050-2053 (2013 edition: impots.gouv.fr was under maintenance):
  - marge brute = FL - (FS + FT + FU + FV): « Chiffres d'affaires nets » minus purchases of goods, their
    stock variation, purchases of raw materials and their stock variation (HT amounts of form 2052);
  - résultat net = HN « Bénéfice ou perte » (DI when HN is missing);
  - crédit clients = (BX + YS) x 360 / (FL + YY), else (BX + YS) x 360 / (FL x (1 + 20 %)): receivables
    TTC with discounted bills, over a revenue TTC, **360** days;
  - crédit fournisseurs = DX x 360 / (FS + FU + FW + YZ), else / ((FS + FU + FW) x (1 + 20 %)): payables
    over **billed** purchases (no stock variation) TTC, 360 days;
  - YS (effets portés à l'escompte), YY and YZ (VAT amounts) are on form 2058-C, which has a « T.V.A. »
    block and an « Effets portés à l'escompte et non échus » line; the code-to-label link of these three
    codes comes from a secondary notice (compta-online), not from the official form;
  - the sector dataset `ratios_inpi_bce_sectors` describes **none** of its fields. That its four ratios
    use the formulas of `ratios_inpi_bce` is a **deduction** (« déduction » in the
    reserves: « formule sectorielle déduite ») from the field names (« Ratios sectoriels
    issus des indicateurs financiers INPI/BCE »), and the division of the two margins by the revenue
    (`part_ca_*`) is published nowhere.
- **Choice**:
  - **comparable with a reserve**: `marge_brute_pct` (the INPI also removes the consumed raw materials;
    ours, `profitability.gross_margin_pct`, only the consumed goods: CTR-01 has no such line) and
    `marge_nette_pct` (denominator of the sector ratio not published). **Never compared**: both delays
    (ours are TTC over HT on 365 days, payables over consumed purchases). Table `COMPARABLE`,
    `NOT_COMPARED`, `RESERVES` in [sector_comparison.py](../backend/agents/sector_comparison.py);
  - **reserve written by the code**: every finding of the Benchmark names its `indicateur_secteur` (enum of
    the two margins; a « bon » or « mauvais » without it, or on a delay, is refused) and the code appends
    the reserve of that margin to its text, exactly once. Each reserve says the sector formula is
    « déduite » of the company-level dataset and carries no number;
  - **v1** (no normalized balance sheet: since INT-01, Streamlit or a failed reading, D36): the real Benchmark tool is
    built with `comparable_only=True` (as `load_copy` in D32: the default tool still returns the four
    indicators) and returns the two margins only, with `definitions` « délais clients et fournisseurs non
    comparés (INPI : bases TTC et 360 jours) ». The model still reads, compares and uses `calculer`; the
    year of the data stays in the end of source added by the code (D32). `SECTOR_YEAR_LINE` is unchanged;
  - **v2** (normalized balance sheet, SPEC `prompt_avec_bilan` and `constats_secteur`): the code computes
    the company value (indicator library, DAT-05), the gap to the median (company - q50, in points), the
    position in the quartiles (q25 and q75 belong to the inner intervals; no position without both) and
    writes the line with the year: « 27,13 % contre une médiane de 25,00 % (exercice 2021), écart +2,13
    points, entre la médiane et le 3e quartile ». No line when the median or the company value is missing.
    The model sends only `type`, `texte`, `indicateur_secteur`; the code fills `chiffre`, `source` and the
    typed sources (sector median, balance sheet lines). No `calculer` in this mode;
  - **cost**: with a NAF code given by the code, the sector is read by the code before the model (journaled
    like a call, kept as evidence) and the model gets the lines with `enregistrer_constats` as its only tool:
    **one** model call instead of 2 to 3. **No** model call when there is no revenue N, no computable
    margin, no source (nor copy), an absent class or no comparable line. Without a given NAF code, the
    activity of the balance sheet is put in the task by the code: 2 calls instead of 3. The v2 prompt is
    584 characters, the v1 prompt 921 (limit 950 unchanged);
  - **absent class**: « Comparaison sectorielle non réalisée : classe NAF XXXX absente des ratios INPI. »,
    CTR-02 code `sector_class_missing` added at the end of the list (after the codes of D32), from the
    reading kept by the code (`RunState.sector_missing`), never for a failure of the source.
- **Tests (written first, `test_benchmark_comparable.py`)**: comparability and reserves, quartile boundaries,
  computed lines, tool in both modes, prompts, v1 and v2 findings, absent NAF code, stale data, source
  failure with and without copy, absent class, company indicator missing or not computable, number of model
  calls. Fake LLM, injected days.
- **Existing tests changed, with the user's agreement**: their Benchmark findings compared the customer delay
  without `indicateur_secteur`, now refused: `test_agent_benchmark.py`
  (`test_benchmark_compares_with_the_real_source_copied_as_is`, now on the gross margin);
  `test_sector_freshness.py` (five findings tests on the gross and net margins; the list of limit codes now
  checked as a prefix); `test_findings_sources.py` (fixture `benchmark_run` on the gross margin; the revenue
  test routes the « avec bilan » prompt of the Benchmark and checks that the revenue source is among the
  sources).
- **DEMO.md**: the voice-over now says only the two margins are compared and that 2021 is flagged as old;
  the trace section names `indicateur_secteur`, the reserve, and the local copy that answers for 4669
  without network.
- **Limit**: the formulas of the sector dataset are deduced, not documented; the v1 model still copies the
  company figures from the Bilan findings (only the indicator and the reserve are enforced); a v2 finding
  carries no CTR-02 `value` (origin `ai` for its text, the line is in `chiffre`).
- **Since BEN-07** ([D73](decisions/D73-sector-cautions.md)): the gross margin is compared for the companies that resell goods only, and a
  reserve starts by saying when the median of the year is unusual.
- **Possible follow-up (not done)**: compare the delays after converting ours to the INPI method (VAT
  **20 %** and 360 days, as the INPI does when the VAT line is missing), with a written reserve (rate
  assumed, discounted bills and stock variation not available in CTR-01).

## D34. Demo company aligned with the persona: Sorvenac Distribution, 4639

- **Context**: DAT-11. The demo company (Mirabel Équipements SAS, D16, NAF 46.69C) did not match the
  persona of the project: a B2B distribution SME in Lyon, about 20 employees, NAF **46.39B** (commerce de
  gros alimentaire non spécialisé). `data/bilan.pdf` and `data/internal/` describe the same company; the
  tests read both by their real paths and checked Mirabel's figures (34 test functions in 13 files).
- **Options**: (a) keep a frozen copy of Mirabel for the tests and move the demo elsewhere: the generic
  checks (`fictif` headers, `.example` domains, « Entreprise fictive », injected email) would check Mirabel,
  not the data shown, and the backend would need a path switch (`tools/rag.py` reads `data/internal`, the
  « Fictif » badge relies on the `data/internal/` prefix, `agents/evidence.py`); (b) replace the data and
  adapt the expected values of the tests. **Choice: (b)**, which weakens no check.
- **Company**: Sorvenac Distribution SAS (fictitious), food wholesale from a warehouse in Lyon. Its name
  and the names of its ten clients were checked with the API recherche-entreprises on 2026-12-27: no
  company answers to them (names with a real homonym were set aside). People sign with a first name and a
  role. No SIREN, phone number, IBAN or real address; emails on `.example` domains.
- **Same story, new figures** (`data/internal/README.md`): revenue 6.0 then 7.2 M€ (+20 %); gross margin
  25.0 % then 20.0 % because discounts rise from about 3 % to about 10 % (one framework contract at 18 %);
  client CL-001 weighs 38.0 % of revenue N; weighted payment delay about 41 then 81 days, receivables
  669 800 then 1 588 800 € (revenue × delay / 365, as before); overdraft 635 900 € in N on the existing
  line « Concours bancaires courants (découvert) », none in N-1. Both years balance; no PDF label added.
  Values kept on purpose so that tests keep their meaning without change: CL-001 share 38.0 %, cash N
  12 000 €, bank loans N 150 000 €, 20 emails + 3 notes + the ratio sheet, 24 months, same columns.
- **Sector reference**: class 4639, band CA 2M-10M (both years), read on 2026-12-27 from the source and
  from the local copy (D32), same answer: exercice 2021, 162 companies; gross margin q25 / q50 / q75
  15.83 / 20.44 / 27.53 %, net margin 1.30 / 3.13 / 5.64 %. The story crosses it: gross margin above the
  median in N-1, under it in N; net margin 3.15 % then 0.44 %, under the first quartile. Class 4669 stays
  in the copy (D32 and its tests).
- **NAF code**: still not written in the PDF (the activity is in words); the demo types `46.39B` in the
  « Code NAF » field (D31): no Sirene lookup for a fictitious document, « Limites » says the code was typed.
- **Fixtures**: `balance_sheet_demo.json` is the new CTR-01 fixture of `data/bilan.pdf` (compared with the
  generator and with the extraction). `balance_sheet_complete.json`, `analysis_v2.json` and
  `balance_sheet_partial.json` stay on Mirabel, unchanged: 55 test functions compute their expected values
  from `balance_sheet_complete.json` (`docs/schemas/balance_sheet.md`).
- **Tests**: new `test_demo_company.py` (no former name in the demo data and guide, client names = names
  checked, sector reference of class 4639 for both years, story against the sector, internal margin
  objective, demo fixture valid). **Existing tests changed, with the user's agreement**, expected values,
  names, labels and file names only: `test_bilan_pdf.py`, `test_internal_data.py` (also the margin
  thresholds, 0.32 / 0.28 → 0.24 / 0.21: food wholesale margins are lower), `test_balance_extraction.py`,
  `test_uploaded_documents.py`, `test_documents.py`, `test_sector_benchmark_tool.py`,
  `test_agent_benchmark.py`, `test_benchmark_comparable.py`, `test_lire_table.py`, `test_rag_index.py`;
  fixture path only: `test_balance_sheet_schema.py`, `test_balance_extraction.py`, `extraction_fakes.py`.
- **Limit**: the figures are invented and only plausible; the agent may propose another code than 46.39B
  when nothing is typed (46.39A, 46.3x); the backup analysis of `docs/DEMO.md` must be redone.

## D35. Plain language: indicator texts and glossary in the screen dictionary, optional `indicator_id` in v1, plain assumptions, finding sentences and limits

- **Context**: UX-10 (P0). The report must be readable by a manager with a financial literacy of 2 out
  of 5. The cards opened on the model's sentence (« valeur N, valeur N-1, écart -X points »), the
  assumptions cited « CTR-01 » and « unit_multiplier », the limits showed raw paths, and no technical
  term was explained.
- **Where the texts live**: in the French / English dictionary of the screen, by `indicator_id`
  (`frontend/src/i18n/indicators.ts`): `label` and `explanation` on the card (everyday words, no
  glossary term, one sentence, no threshold nor judgment), `detail` in the UX-03 panel (accounting
  terms, TTC / HT). They say nothing the registry formulas and assumptions do not say; receivables
  and payables are never a payment delay. The backend keeps writing French only.
- **v1 contract**: the screen served by the API (v1) did not know the indicator of a finding. Choice
  (with the user): an optional `indicator_id` (id or `null`) added after the seven v1 fields, which
  do not change (`backend/api.py`, `docs/API_CONTRACT.md`). The rows of `analysis_view` (Streamlit,
  chat) are not touched. An older API or saved file without it gives `null`: no plain text, the card
  as before.
- **Registry guard**: `tests/unit/indicator-texts.test.ts` reads `backend/indicators/registry.py` as
  text and requires the three texts in both languages for each `indicator_id="…"`;
  `test_indicator_ids_readable.py` checks that this reading finds exactly `REGISTRY`.
- **Glossary**: 27 terms (`src/report/glossary.ts` finds them, `src/i18n/glossary.ts` defines them).
  A term is a `<button aria-expanded aria-controls>` whose text is the term alone; click, tap, Enter or
  Space shows the definition right after it, Escape or a second activation hides it, the focus stays.
  Not the `popover` API (jsdom does not run it). Found in the finding sentence (with the DAT-08 marks),
  the detail, the assumptions, « Limites » and the summary (not its titles); first occurrence per text
  only. The 44 px touch target is an absolute `::after`: the spacing of the lines does not change. On a
  phone these targets cover a part of the lines above and below: a `::before` over the text of a term
  keeps a tap on it for that term (at 390 px, 76 of 840 taps opened a neighbour without it, none with
  it). A button is one box: a term is never cut at the end of a line, so a sentence can take one more
  line. Two keyboard tests of UX-03 now accept glossary buttons between the panel labels (with the
  user's agreement).
- **Assumptions**: « CTR-01 » becomes « les données lues dans le bilan », « unit_multiplier » becomes
  « l'unité des montants indiquée dans le bilan », same meaning (`test_assumptions_plain_words.py`).
  The receivables assumptions had no internal id: `analysis_v2.json` stays unchanged.
- **Finding sentence**: in both Bilan prompts, only the « texte : » instruction changes: « cette
  année », « l'année précédente », « hausse de X points » / « baisse de X points », X being the gap of
  calculer without its sign; same numbers, same classification rules. DAT-08 compares numbers in
  absolute value and reads « points » as a gap between two percentages: these sentences stay sourced
  (checked on the complete fixture). The two tests that expected the former example follow the new one
  (`test_report_quality.py`, `test_last_turn_and_language.py`, with the user's agreement).
- **« Limites »**: the text of a limit cites no internal identifier: neither `unit_multiplier`,
  `document.currency`, « CTR-01 » nor a path such as `balance_sheet.assets.inventories`. Each of the 37
  lines has an everyday French name (`LINE_NAMES_FR` in `backend/indicators/balance_sheet.py`;
  `LINE_ITEMS` is read from that table, so a line cannot exist without a name), made of the words
  printed on a balance sheet so that the manager finds the line. Not the `FIELD_HINTS` of the
  extraction, which are part of a prompt. Rewritten: the cause of « non calculable », the messages
  `NEGATIVE_AMOUNT`, `NON_FINITE_AMOUNT` and the net income note of `extraction/validation.py`,
  `BALANCE_SHEET_INVALID_LINE`. « bilan normalisé » becomes « bilan » in the four fixed sentences
  that had it (`INCONSISTENCY_PREFIX`, `CHECK_WARNING_PREFIX`, `INDICATORS_UNIT_LINE`,
  `more_inconsistencies_line`).
- **Limits, what does not change**: `fields` keeps the CTR-01 paths; the `motif` of
  `calculer` and the refusal of `enregistrer_constats` keep their wording. That refusal was cut out of
  the text of the limit: the two wordings are now separate (`plain_cause` and `technical_cause`,
  `backend/agents/limit_causes.py`) and compared case by case in `test_limits_plain_words.py`, which
  also checks the 37 lines and every field of `document`. A reason without a plain wording is logged
  and shown as « donnée du bilan non utilisable ». `test_limit_for_an_unreported_unit_multiplier_says_so`
  now expects « unité des montants » (with the user's agreement).
- **Limit**: the finding sentence is still written by the model (the prompt asks, nothing forces it);
  the source of a computed finding still says « bilan.pdf, bilan normalisé : … »; the messages of
  `validate` that no screen shows (`SCHEMA_INVALID`, `IDENTITY_UNVERIFIABLE`,
  `UNIT_MULTIPLIER_NOT_REPORTED`) keep the technical names; an analysis saved before this change
  keeps its former limits; the Markdown export and the chat are not covered by the glossary.

## D36. End-to-end analysis: balance sheet read before the agents, CTR-02 served on request, findings completed by the code

- **Context**: INT-01 (P0). `POST /api/analysis` never gave a normalized balance sheet to `run_analysis`: the
  extraction (DAT-01, DAT-02), the indicators computed by the code (D22), their limits and the Benchmark with
  a balance sheet (D33) ran only in the tests. A real analysis of the demo company also showed six defects:

  | Defect | Cause | Answer |
  |---|---|---|
  | Gross margin (25 % then 20 %) in no finding, nor compared to the sector | The model picks its ratios, nothing required that one; the comparison copied the figures of the Bilan findings | Required indicators, written by the code when the model leaves them out |
  | Current ratio in « Ce qui va bien » and in « Ce qui va mal » | Recorded twice: above 1 (« bon ») and falling (« mauvais ») | One indicator has one side, a second one is refused |
  | Discounts and the 38 % client absent from the synthesis | Intended: this data is fictitious (D5) and the prompt keeps it out of the three sections | Kept as is, with the user: shown in their findings, marked « Fictif » |
  | « 0.9 % », « 1.33 ratio », « 809900 EUR vs 192300 EUR » | The model copies the numbers of the tool results | Rewritten by the code |
  | A `.md` file name in a sentence | The model quotes the reference given by `rechercher_rag` | Taken out of the sentence by the code, kept in the source |
  | Actions written twice | The Bilan and the Synthèse both wrote some | Only the Synthèse may record an action |

- **Choice** (plan agreed with the user):
  - **the balance sheet is read before the agents, by the API only**
    ([balance_sheet_reader.py](../backend/services/balance_sheet_reader.py), the only caller of the
    extraction; [api_session.py](../backend/api_session.py)): one model call, two at most, on the model of the
    specialists. It is the first step of the progress (`extraction`), its calls and tokens are in the totals.
    `create_app(sheet_reader=…)` injects another reader; without real providers there is none, so the
    existing tests and Streamlit behave as before;
  - **a failed reading never loses the analysis**: `read_balance_sheet` never raises. It gives one of seven
    closed reasons (`scanned_pdf`, `no_statement_table`, `model_unavailable`, `model_answer_unreadable`,
    `invalid_output`, `no_computable_indicator`, `read_failed`), the agents read the document as before, and
    « Limites » say it in plain words (code `balance_sheet_not_used`, added at the end of the list). A balance
    sheet on which no indicator is computable counts as a failure: the Bilan would have nothing to record;
  - **v2 on request, v1 by default**: `?contract=2` on the routes that return the analysis
    ([analysis_v2.py](../backend/analysis_v2.py)). The React screen asks for it: only v2 gives each computed
    figure as a number, with its formula, its inputs and their page in the PDF, which the detail of a
    finding shows. v1 does not change, and answers instead of v2 when v2 would say less (no computed
    value, or a limit without code).
    Optional `figure_text` in the schema: the figure of a finding without structured value, refused next to
    a value;
  - **rules on the findings** ([finding_rules.py](../backend/agents/finding_rules.py), given by the API only):
    six required indicators (growth, gross, operating and net margin, current ratio, receivables in days)
    and the comparable margins. What the model leaves out is written by the code and recorded through the
    tool of the model, so with the same value, sources and trace. Good or bad comes from the direction and
    the threshold of the Bilan prompt (a test compares the two tables); for the Benchmark, from the median:
    « mauvais » under it, « bon » from it up;
  - **readable texts** ([readable_text.py](../backend/agents/readable_text.py)): decimal comma, thousands, « € »,
    « contre », no « ratio » after a decimal number, no `.md`, `.csv` or `.json` name in a sentence. Applied when a
    finding is recorded, to the final answer and to the figures shown. Only the writing changes: when the
    values read before and after differ, the line keeps its numbers as written.
- **Found by the real analyses, then fixed** (tests first):
  - the first one still had the gross margin in both sections, « bon » for the Benchmark although it was
    under the median: hence the side of the median, said to the model with each comparison line;
  - with 12 Bilan findings, the result shown to the orchestrator passed its 4 000 characters and lost the last
    two, precisely those added by the code: the required indicators now come first in that result;
  - in v2 an internal finding lists one source per cell read (52 on a real one): the screen shows eight at most,
    beyond that the first six, then « Voir les N autres sources ».
- **Measured on 2026-12-27**, two real analyses of `data/bilan.pdf` (code 46.39B typed), with
  `LLM_MODEL=deepseek-ai/DeepSeek-V4.1-Flash-1017` and `thinkingmachines/Inkling-2-Small` for the internal data:

  | | Calls | Tokens (in + out) | Duration | Cost |
  |---|---|---|---|---|
  | No. 1, API just started | 18 | 70 162 + 11 446 | 118 s, of which 70 s waiting for the internal search model | about $0.034 |
  | No. 2, final code | 18 | 81 559 + 10 353 | 42 s | about $0.036 |

  The reading of the balance sheet is 1 of these calls: about 2 900 tokens, 3.5 s, $0.002. Cost computed from the
  public Together prices of that day, per million tokens: $0.30 in and $1.20 out for DeepSeek, $0.30 and $1.00 for
  Inkling. Not measured again with the default model of D18.
- **Checked** on the real screen: [CHECKLIST_INT-01.md](CHECKLIST_INT-01.md), 21 points.
- **Tests (written first)**: `test_balance_sheet_reader.py`, `test_readable_text.py`, `test_finding_rules.py`,
  `test_result_v2.py`, `test_end_to_end_integration.py`, `frontend/tests/unit/report-figure-text.test.ts`,
  `frontend/tests/components/screen-contract.test.tsx`. **Existing tests changed, with the user's agreement**, no check
  removed: `test_balance_extraction.py` (the extraction is called by its reader only, no longer by nobody),
  `test_benchmark_comparable.py` (exact list of limit codes, with the new one at the end),
  `test_analysis_contract_v2.py` (the contract says « served on request »).
- **Limit**:
  - on the English screen, the computed numbers and the labels are in English, but the sentences and the
    figures sent as text (Benchmark, internal data, actions) stay in French, marked as such for screen readers;
  - Streamlit does not read the balance sheet; the sector comparison covers year N only; `finding_ids` is always
    empty; a scanned PDF is still refused at upload (no text recognition);
  - a required indicator that cannot be computed gets a limit, not a finding; one without a previous year
    gets a finding only when it passes the risk threshold;
  - the first analysis after the API starts can wait for the internal search model (loaded in 24 s and 105 s
    in the two runs);
  - the model still chooses its other findings and writes its sentences: two analyses differ in their wording.
- **Alternatives rejected**: v2 by default (breaks every v1 reader); a separate v2 route (two routes to keep in
  step); stopping the analysis when the reading fails; asking for the gross margin in the prompt only (nothing
  guarantees it); one more model call to remove duplicate actions; putting the fictitious data in the synthesis.
