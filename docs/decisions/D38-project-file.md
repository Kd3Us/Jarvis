# D38. One project file, versioned, that says what it does not hold

Same format as [DECISIONS.md](../DECISIONS.md). Ticket CTR-03. The contract only: UX-05 writes and reads the file.

- **Context**: Echo keeps an analysis in memory only, and deletes it after 24 hours (QUA-05). The
  user needs a file to keep it and load it again. The « Analyse enregistrée » file of the demo exists already, without
  the balance sheet or the chat.
- **Choice**: [echo_project.v1.schema.json](../schemas/echo_project.v1.schema.json) and its
  [guide](../schemas/echo_project.md):
  - **three parts**: the normalized balance sheet (CTR-01), the analysis, the chat. The two existing schemas are
    referred to, not copied;
  - **the analysis is the saved analysis of Echo, unchanged**, not the CTR-02 answer: `loads_analysis()` reads it
    today, and it is the only form from which the report can be built again (with the « Analyse enregistrée » notice
    on top);
  - **what is missing is written in the file** (`not_exported`): the PDF, its text, the human decisions. A missing
    balance sheet always comes with its reason;
  - **an unknown version is refused as a whole**, with a message. The objects refuse a key they do not know, so any
    change of the structure raises `version`. The definitions taken from CTR-01 and CTR-02 can still change until UX-05
    writes the first real file: it freezes them;
  - **`expires_at` is the end of the copy kept by Echo**, not of the file;
  - named `echo_project`: the name in the backlog, `jarvis_project`, is older than the new name of the product (CTR-06).
- **Consequence**: a field added to the saved analysis breaks the contract test: the version must then be raised on
  purpose. An approval cannot travel in a file: the schema refuses it, and the loader ignores it.
- **Tests (written first)**: `test_project_format.py`, on a fixture whose analysis is written by the real code with a
  fake model (`make_project_fixture.py` rebuilds it).
- **Limit**: the file is readable by whoever has it: neither encrypted nor signed, so Echo cannot tell whether someone
  changed a figure in it. The routes that write and read it came with UX-05 ([D61](D61-project-export-import.md)).
- **Alternatives rejected**: the CTR-02 answer as the analysis (display fields, the analysis cannot be built again from
  it); accepting an unknown version « as far as possible » (a figure could be lost without a word); the PDF inside the
  file (heavier, and the most sensitive document would leave with every copy).
