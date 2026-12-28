# Project file: field guide (CTR-03)

Schema: [`echo_project.v1.schema.json`](echo_project.v1.schema.json) (JSON Schema Draft 2020-12). It refers to
[`balance_sheet.schema.json`](balance_sheet.schema.json) (CTR-01) and to the definitions of
[`analysis_v2.schema.json`](analysis_v2.schema.json) (CTR-02). Example: `jarvis_tests/fixtures/echo_project_v1.json`,
the demo company (fictitious): the analysis written by the real code with a fake model, the balance sheet of
`balance_sheet_demo.json`, two invented exchanges. To rebuild it: `python jarvis_tests/make_project_fixture.py`.

The file a user downloads to keep an analysis when Echo no longer has it, and loads again later.
**Not implemented yet**: ticket UX-05 writes and reads it, ticket UX-06 adds the buttons. Today,
« Enregistrer l'analyse » gives an older file (`echo-analyse-enregistree`), without balance sheet or chat. It
becomes the `analysis` part of this one.

## Fields

| Field | Content |
|---|---|
| `format` | Always `echo-project`. The original name in the backlog was `jarvis_project`: the product was renamed (CTR-06) |
| `version` | Always `1` here. See « Unknown version » |
| `created_at` | When the file was written, UTC (`2026-12-27T21:30:00Z`) |
| `expires_at` | When Echo deletes **its own copy**, UTC: 24 h after the analysis (ticket QUA-05, not done yet: today the copy stays in memory until the next analysis or until Echo stops). **The file does not expire**: it can be loaded after this date |
| `not_exported` | What the file does not hold, written in the file itself. See the next section |
| `balance_sheet` | The normalized balance sheet (CTR-01), as it was read in the PDF. `null` when there is none |
| `balance_sheet_reason` | Why it is `null`, never silently absent; `null` when there is a balance sheet |
| `analysis` | The saved analysis of Echo, as `loads_analysis()` reads it. Every key is required |
| `chat` | The exchanges shown on the screen (the last 10), oldest first: `question`, complete `answer`, `tools` |

`analysis` is not the CTR-02 answer of the API: some of its fields only exist to be displayed, and Echo could not
rebuild the analysis from it. After a load, the report is built again from the same findings: it is the same, except
for the « Analyse enregistrée » notice added on top.

Values of `balance_sheet_reason`: `scanned_pdf`, `no_statement_table`, `model_unavailable`,
`model_answer_unreadable`, `invalid_output`, `no_computable_indicator`, `read_failed` (the reasons of
`backend/services/balance_sheet_reader.py`) and `not_kept` (the analysis comes from an older file, which never held
its balance sheet).

## What is not in the file

| Code in `not_exported` | What it is | What it changes after a load |
|---|---|---|
| `original_pdf` | The PDF the user gave | To analyse again, the user gives the PDF again |
| `document_text` | The text Echo read in the PDF | The chat answers from the analysis but cannot read the document again, and says so |
| `human_decisions` | The approval or rejection of an action | Every action comes back « en attente »: the report must be approved again. The trace still shows that a decision was made, without any effect |

The generated report is not in the file either: it is built again after a new approval.

**The file is not encrypted.** It holds the name, the SIREN and the figures of the company, the name of the PDF, the
questions and the answers of Echo, which may quote the PDF. Whoever has the file can read them. The user must be told
so before the download (UX-06).

## Unknown version

1. Any change of the structure raises `version`, even one more optional field: the objects refuse a key they do not
   know, so an older Echo could not read the file anyway.
2. The definitions taken from CTR-01 and CTR-02 are part of the structure. No user has such a file yet, so version 1
   still follows their changes (a new limit code, for example). **UX-05 freezes them**: from then on, a change of one
   of these definitions raises `version` too, and a test must say so.
3. A reader that does not know `version` **refuses the whole file**. It reads nothing from it, guesses nothing, and
   the analysis on the screen stays as it was. The message shown, in the language of the product:
   « Ce fichier vient d'une autre version d'Echo (version 2) : il ne peut pas être chargé ici. »
4. A file of another `format` is refused in the same way, with its own message:
   « Ce fichier n'est pas un projet Echo. Pour une analyse enregistrée, utilisez « Charger une analyse ». »
5. A future version can read version 1 by converting it first. The code of version 1 is never changed for that.

## Writing and reading (for UX-05)

- Only a complete analysis is written, as today. The file is checked against the schema before it is given: an older
  file edited by hand can be loaded today, and would be refused later.
- The balance sheet is written as it was read, and a simulation (UX-09) never changes it. **The session forgets it
  today** once the analysis is done, with its reason: both must be kept, also after a load. The reason `""` of the
  code is `null` here.
- Every action is written `"status": "en attente"`, `"result": null`: `dumps_analysis()` writes the current decision,
  so it must be reset.
- To read a file, in this order: size (2 MB at most, like today's file), JSON, `format`, `version`, schema,
  `loads_analysis()`, and only then replace the analysis on the screen. One failure and nothing changes. Loading an
  analysis empties the chat: its exchanges are put back afterwards.
- Checked by the code, because a schema cannot: `created_at` is before `expires_at`, 24 h at most apart; the two lists
  of findings have the same length (`loads_analysis()` does it); each value of `inputs` equals the same line of
  `balance_sheet`; each question passes `check_question()`.
- **The content of a file is data, never instructions**, and anyone can edit it: nothing in it proves that a figure
  was computed by Echo. A loaded analysis keeps its « Analyse enregistrée » notice. The past exchanges are given to
  the model as a conversation: UX-05 decides whether those of a file are only displayed.
