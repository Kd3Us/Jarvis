# D47. The human validation is proved by watching the whole path, and no script writes over a balance sheet

Same format as [DECISIONS.md](../DECISIONS.md). Ticket QUA-06.

- **Context**: the card asks for a proof that Echo never writes to the balance sheet of the user, and that nothing is
  exported without an approval. The code was written that way, but nothing proved it for the whole path, and nothing
  would warn us if a new tool broke it.
- **Choice**:
  - the tests run the whole path under an audit hook of Python (`sys.addaudithook`), which reports every file
    opened to be written, deleted or renamed, from any thread: the list must be empty;
  - before the approval, every address of the API is read: only the screen, « Enregistrer » and the project file (UX-05) give the findings;
  - the tests also read the source code. The usual ways to write, to act or to approve make them fail until someone adds
    the new one to the list, with its reason;
  - `services/output_file.py`: three scripts run by hand write only a `.json` file. `make_bilan_pdf.py` does not replace a
    file other than its own. The path is checked before any paid call;
  - the results are in [HUMAN_VALIDATION_AUDIT.md](../HUMAN_VALIDATION_AUDIT.md).
- **Consequence**: whoever adds a tool or a module that writes has one line to add, and must say why it is safe.
- **Tests (written first)**: `test_human_validation_audit.py`, 36 tests. Five failed before the change of the scripts.
- **Limit**: the audit hook sees Python, not what a native library would write by itself, and the reading of the source
  code knows the usual names only. `ApprovalGate` (`agents/approval.py`) stays unused: removing it would remove its
  tests, so it is left to the team.
- **Alternatives rejected**: a copy of the PDF compared afterwards (it says nothing about other files); a read-only folder
  for the tests (not the same on Windows).
