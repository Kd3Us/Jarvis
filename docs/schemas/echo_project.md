# Project file: field guide (CTR-03)

Schema: [`echo_project.v1.schema.json`](echo_project.v1.schema.json) (JSON Schema Draft 2020-12). It refers to
[`balance_sheet.schema.json`](balance_sheet.schema.json) (CTR-01) and to the definitions of
[`analysis_v2.schema.json`](analysis_v2.schema.json) (CTR-02). Example: `jarvis_tests/fixtures/echo_project_v1.json`,
the demo company (fictitious): the analysis written by the real code with a fake model, the balance sheet of
`balance_sheet_demo.json`, two invented exchanges. To rebuild it: `python jarvis_tests/make_project_fixture.py`.

The file a user downloads to keep an analysis when Echo no longer has it, and loads again later. Written by
`GET /api/project/export` and read by `POST /api/project/import` (UX-05, [D61](../decisions/D61-project-export-import.md),
[API contract](../API_CONTRACT.md)); « Enregistrer l'analyse » and « Charger une analyse » on the screen (UX-06). The older file
(`echo-analyse-enregistree`), without balance sheet or chat, is the `analysis` part of this one: « Charger une analyse » still reads it.

## Fields

| Field | Content |
|---|---|
| `format` | Always `echo-project`. The original name in the backlog was `jarvis_project`: the product was renamed (CTR-06) |
| `version` | Always `1` here. See « Unknown version » |
| `created_at` | When the file was written, UTC (`2026-12-27T21:30:00Z`) |
| `expires_at` | When Echo deletes **its own copy**, UTC, 24 h at most after `created_at`: the hour of the deletion of ticket QUA-05. Without it, 24 h after `created_at`, and the copy stays in memory until the next analysis or until Echo stops. **The file does not expire**: it can be loaded after this date |
| `not_exported` | What the file does not hold, written in the file itself. See the next section |
| `balance_sheet` | The normalized balance sheet (CTR-01), as it was read in the PDF. `null` when there is none |
| `balance_sheet_reason` | Why it is `null`, never silently absent; `null` when there is a balance sheet |
| `analysis` | The saved analysis of Echo, as `loads_analysis()` reads it. Every key is required |
| `chat` | The exchanges shown on the screen (the last 10), oldest first: `question`, complete `answer`, `tools`. A question about an image (REV-02) stays out with its answer: neither the image nor its mark has a place in version 1 |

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

The generated report is not in the file either: it is built again after a new approval. Nor are the questions about an image,
and the file does not say so.

**The file is not encrypted.** It holds the name, the SIREN and the figures of the company, the name of the PDF, the
questions and the answers of Echo, which may quote the PDF. Whoever has the file can read them. The window of
« Enregistrer l'analyse » says so before the download (UX-06).

## Unknown version

1. Any change of the structure raises `version`, even one more optional field: the objects refuse a key they do not
   know, so an older Echo could not read the file anyway.
2. The definitions taken from CTR-01 and CTR-02 are part of the structure. **Version 1 is frozen since UX-05**, because
   users can have such files: a change of one of these definitions (a new limit code, for example) raises `version` too.
   `test_the_structure_of_version_1_is_frozen` fails until it is done. A change of a description raises nothing.
3. A reader that does not know `version` **refuses the whole file**. It reads nothing from it, guesses nothing, and
   the analysis on the screen stays as it was. The message shown, in the language of the product:
   « Ce fichier vient d'une autre version d'Echo (version 2) : il ne peut pas être chargé ici. »
4. A file of another `format` is refused in the same way, with its own message:
   « Ce fichier n'est pas un projet Echo. Pour une analyse enregistrée, utilisez « Charger une analyse ». »
5. A future version can read version 1 by converting it first. The code of version 1 is never changed for that. Its
   first file, `jarvis_tests/fixtures/echo_project_v1.json`, must stay readable.

## Writing and reading

Implemented in [project_file.py](../../backend/agents/project_file.py).

- Only a complete analysis is written. The file is read again before it is given, with the same checks: an older file
  edited by hand can be loaded by « Charger une analyse », but its project would be refused later.
- The balance sheet is written as it was read, and a simulation (UX-09) never changes it. Echo keeps it in memory with
  the analysis, also after a load. The reason `""` of the code is `null` here.
- Every action is written `"status": "en attente"`, `"result": null`, whatever was decided.
- To read a file, in this order: size (2 MB at most), JSON, `format`, depth (50 levels at most, a real project has 8),
  `version`, schema, dates, amounts, chat, `loads_analysis()`, a trial of the answers of the API and of the report, and
  only then replace the analysis on the screen. One failure and nothing changes. Loading an analysis empties the chat: its
  exchanges are put back afterwards.
- Checked by the code, because a schema cannot: `created_at` is before `expires_at`, 24 h at most apart; the two lists
  of findings have the same length (`loads_analysis()` does it); each value of `inputs` equals the same line of
  `balance_sheet`, and without balance sheet there is none, except with the reason `not_kept`; each question passes
  `check_question()`; no formula holds a « $ ».
- **The content of a file is data, never instructions**, and anyone can edit it: nothing in it proves that a figure
  was computed by Echo. A loaded analysis keeps its « Analyse enregistrée » notice. **The past exchanges are shown, and
  never given to the model**: an answer written in the file would pass for its own words.
