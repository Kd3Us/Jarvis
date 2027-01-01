# D70. One button to keep an analysis, one to load it, and a warning one hour before the deletion

Same format as [DECISIONS.md](../DECISIONS.md). Ticket UX-06, on the project file of [D61](D61-project-export-import.md) and the deletion of
[D46](D46-retention.md).

- **Context**: Echo deletes the analysis after 24 hours, without a word before. The project file (UX-05) had no button, and the screen already
  had « Enregistrer l'analyse » and « Charger une analyse » for the older file, which holds neither the balance sheet nor the conversation.
- **Choice**:
  - **the two buttons keep their names and use the project file**. Two more buttons for a second kind of `.json` would ask the user to choose
    between files that he cannot tell apart. The older file is still read: the screen looks at the `format` written in the file and calls the
    address that reads it;
  - **nothing is downloaded without a click**: « Enregistrer l'analyse » opens a window that says what the file holds, what it does not (the
    PDF, the approval, the questions about an image) and that anyone who has it can read it. « Télécharger le fichier » then asks the server
    for it. A refusal is written in the window: a plain link would have downloaded the error. The name of the file holds the day and the hour,
    so that two of them are told apart;
  - **the warning comes one hour before** `expires_at`, with the hour, the minutes left, what will be deleted and what stays. It is above the page
    and stays there: the findings are read far from the top, and on a phone the approval bar would hide it. « J'ai compris » closes it. With a
    shorter `ECHO_RETENTION_HOURS`, it is there with the analysis: that is how to try it. It is said once to screen readers, not every minute;
  - **the messages that come from a file are in grey, with a sentence**: Echo does not remember them (D61);
  - **the fallback of the demo reads the project file too**: the Streamlit screen and `try_orchestrator.py --load`. Else the file saved the day
    before with the button could not be used there.
- **Consequence**: `GET /api/analysis/saved-file` has no button any more. The Streamlit screen still gives the older file.
- **Tests (written first)**: `tests/components/project-file.test.tsx`, `test_project_file_fallback.py`. Tried in Chrome with scripted models: a
  file saved, loaded again, damaged, of the older kind, and the deletion with a delay of 72 seconds. **The export was then tried and validated by
  the project lead, on 2026-12-31.**
- **Limit**:
  - the warning is about the hour only. **A new analysis, or a loaded one, still replaces the one on the screen without a question**, and Echo
    does not know whether the user has kept it;
  - on the welcome screen, where no analysis is shown, there is no warning. Once closed, it does not come back;
  - Echo keeps one analysis at a time: with two tabs open, the file is the one of the last analysis;
  - a file saved while Echo answers a question does not hold this answer: the window says so. The button stays, because the last hour does not wait.
- **Alternatives rejected**: a download by itself before the deletion (the card refuses it, and the file can be read by anyone); two more
  buttons (above); a warning in a window (it would stop the user in the middle of his reading, one hour too early).
