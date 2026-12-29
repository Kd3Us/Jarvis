# D46. Everything the user gives is deleted after 24 hours, by the program itself

Same format as [DECISIONS.md](../DECISIONS.md). Ticket QUA-05.

- **Context**: Echo promises to keep the data 24 hours at most. Until now it stayed in memory as long as the API ran: days,
  if nobody stopped it. The course asks to tell the user that the data goes to an outside provider.
- **Choice**:
  - the delay starts when the PDF or the saved analysis arrives. A question does not extend it: a promise of 24 hours
    that moves is not a promise;
  - **a thread checks every minute** ([retention.py](../../backend/services/retention.py)), and the session checks before
    each answer: the data goes even if nobody comes back. An analysis or an answer in progress ends first;
  - the age is the longest of the two clocks of the computer: one goes on during a sleep, the other ignores a change of
    the date. The screen does the same, and checks every minute: a timer of several hours can stop during a sleep;
  - `ECHO_RETENTION_HOURS` can shorten the delay, never extend it. A wrong value is 24 hours;
  - the same check deletes the expired SIREN lookups and the temporary files a crash left. Only the files with our
    prefix and the exact form of our names are touched;
  - `expires_at` is in the view: the screen forgets the analysis at the same hour, even if the API is stopped. UX-06 can
    use it for its warning;
  - **on the welcome screen, the notice is just above the button that sends the document**, with the name of the service in
    use and its rules (`GET /api/privacy`). The whole table is in [PRIVACY.md](../PRIVACY.md).
- **Consequence**: an analysis left open the day before is gone the next morning if it is older than 24 hours. The user
  keeps it with « Enregistrer l'analyse ».
- **Tests (written first)**: `test_retention.py` (the data is really freed from memory, no route gives it, the server
  deletes alone the analysis, the lookups and its files, the files of other programs stay),
  `tests/components/privacy.test.tsx` (the screen, after a sleep, with a wrong date, with the server stopped).
- **Limit**: the promise is about the React screen and its API, not about the Streamlit fallback. **The provider applies its
  own rules.** On our account « Prompt storage » stays off (decided by the project lead on 2026-12-28), so the provider keeps neither
  the prompts nor the answers: by its documentation, not by a check of ours (PRIVACY.md).
- **Alternatives rejected**: a check only when a request arrives (the data would stay for a user who never comes back); a
  delay that restarts at each question; deleting every file named `echo_*` of the temporary folder (it could belong to
  another program).
