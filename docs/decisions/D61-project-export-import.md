# D61. The project file is checked as a whole, and its past conversation is only shown

Same format as [DECISIONS.md](../DECISIONS.md). Ticket UX-05. It writes and reads the format of
[D38](D38-project-file.md).

- **Context**: an analysis only lives in the memory of Echo: the next one replaces it, and it will be deleted after 24
  hours (QUA-05). « Enregistrer l'analyse » keeps the analysis, but neither its balance sheet nor the conversation.
- **Choice**: `GET /api/project/export` and `POST /api/project/import`, in
  [project_file.py](../../backend/agents/project_file.py):
  - **all or nothing**: the whole file is checked, then its answers and its report are really made, and only then does it
    replace the analysis on the screen. The user gets one of three messages: another version, not a project, damaged or
    changed. The log gets the step that failed, nothing of the content;
  - **what Echo gives can be loaded again**: the export reads its own file, with the same checks, before giving it;
  - **the past conversation is shown, and never sent to the model**. Anyone can edit the file: a sentence written in it
    would pass for the words of the assistant. Each message that comes from the file says so (`restored`), so that the
    screen can say that Echo does not remember it (UX-06);
  - **the balance sheet stays in memory with the analysis**, after the analysis as after a load, and goes away with it.
    Before, it was forgotten at the end of the analysis;
  - **each amount used by a calculation must be the one of the balance sheet of the same file.** The sentences and the
    results are not compared with anything;
  - **an exchange the format does not know stays out of the file**, instead of making the export fail: the questions about an
    image (REV-02). The buttons (UX-06) must say so;
  - **version 1 is frozen**: a test compares the structure of the schema, CTR-01 and CTR-02 included, with the one of
    today. Just before, two texts that could be blank no longer can (the agent of a finding, an assumption), as in CTR-02.
- **Consequence**: a new limit code or a new field of the balance sheet now raises the version of the file, with a
  conversion of version 1. The older file and its two routes do not change. The export gives the findings before the
  approval of the report, like « Enregistrer l'analyse »: intended, the approval is about the final report (project lead,
  2026-12-28, [audit](../HUMAN_VALIDATION_AUDIT.md)).
- **A small file could block Echo**, by « Charger une analyse » as by the import: a few thousand characters repeated in a
  sentence of « Limites » or in a figure took from ten seconds to hours to read. The three modules concerned read each
  character a fixed number of times now, with the same results: compared on 400 000 texts and 4 million sentences, no
  difference ([limits_v2.py](../../backend/agents/limits_v2.py), [text_numbers.py](../../backend/agents/text_numbers.py),
  [readable_text.py](../../backend/agents/readable_text.py)).
- **Tests (written first)**: `test_project_file.py`, with files damaged or trapped on purpose.
- **Limit**: the file is neither signed nor encrypted. Someone who changes a sentence or a result in it changes the report,
  which only says « Analyse enregistrée ». The PDF is not in the file: to analyse again, or to let the chat read a page,
  the user gives it again. A file of 2 MB filled with numbers still takes about a minute.
- **Alternatives rejected**: giving the past answers to the model (see above); calculating the indicators again at each
  load (a formula corrected later would make an honest file unreadable); keeping projects on the server (accounts and
  storage that Echo does not have, [D37](D37-no-user-account-connection.md)).
