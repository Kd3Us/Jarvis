# D66. The invented data of the demo are used for the demo only

Same format as [DECISIONS.md](../DECISIONS.md). Ticket DAT-13, asked by the project lead on 2026-12-29 after his real trials. Narrows D5,
D14 and D34, changes the paper of D49.

- **Context**: the internal data (`data/internal/`: sales, customers, e-mails) are invented and describe the company of
  `data/bilan.pdf`. The Interne agent and the chat read them for every balance sheet. So the analysis of a user, its report and its
  files spoke of sales and customers that are not his: marked « Fictif », but out of place. The PDF for the bank leaves these
  findings out, and still printed « Contient des données fictives » and the limit about them.
- **Choice**:
  - **the demo is one file**, `data/bilan.pdf`, compared to the byte ([demo_data.py](../../backend/agents/demo_data.py)). The name of a file
    and the words in it are never enough;
  - for any other document, `run_analysis` takes the agents on invented data (`donnees_fictives`) off the list: the orchestrator does not know
    them, and « Limites » does not say that one is missing. The two screens and the scripts all go through it;
  - the chat has `rechercher_rag`, and the sentences of its prompt about it, only for this file, or for a loaded analysis that used
    these data. For any other the screen does not announce the search either, even when the model asks for it;
  - the PDF for the bank announces invented data only when the document itself says that its company is invented. The limit about the
    internal findings leaves with them. The screen shows both.
- **Consequence**: a user gets three agents, Bilan, Benchmark and Synthèse. Nothing tells him why a figure moved (discounts, a customer who
  pays late): this needs the data of his own company ([D59](D59-session-folder.md)).
- **Limit**:
  - a copy of the demo saved again by another program is another file, so its analysis has no internal data. Neither have the three other
    printings of the same accounts (`jarvis_tests/fixtures/layouts`);
  - an analysis or a project saved before this change keeps the internal findings it had, and its chat still searches these data: the
    file does not say whether it is the demo. Run the analysis again;
  - nothing on the PDF for the bank says any more that the company of the demo is invented. Only its balance sheet does (and the mention, when a
    SIREN is typed: D31).
- **Alternatives rejected**: the name of the company read in the PDF (a document that quotes it would bring the data back); a box to tick
  (one more choice for the user, and a wrong one shows him invented customers); the findings removed at the end (the models would still
  read these data, and Echo would pay for it).
- **Tests (written first)**: `test_demo_data_only_in_the_demo.py` (every agent and the chat ask for these data on another file: no customer,
  no file name in what they read, on the screens, in the report nor in the files; the demo keeps everything), `bank-report.test.tsx`,
  `report-model.test.ts`, `chat-stream.test.tsx`.
