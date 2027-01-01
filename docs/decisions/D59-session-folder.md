# D59. Several documents in one session: not before the defence, on the roadmap

Report of a spike, kept with the decisions ([DECISIONS.md](../DECISIONS.md)). Ticket DOS-01, tried on 2026-12-28, no code kept.
**Proposed by the spike, to validate by the project lead.**

- **Question**: can the user drop several documents (balance sheet, emails, notes, last year's accounts) and let the agents
  search them?
- **Recommendation**: **no-go before the defence, go for the roadmap**. DOS-02 and DOS-03 stay blocked until then. Dates used here, to
  validate: freeze on 5 January, defence in the week of 11 January. The place of this item on the roadmap is left to the project lead:
  this spike compares it with no other.

## Value

- Today the Interne agent reads `data/internal/` only: emails, notes, customers and sales of the fictitious company of the demo
  ([interne.py](../../backend/agents/specialists/interne.py)). For a real company, this half of the analysis (why the margin falls,
  who pays late) has no data about the company: Echo could still show findings taken from the demo data, marked as fictitious. It
  does not any more ([D66](D66-demo-data.md)). The folder would bring real data.
- For the defence, it adds little to show: the demo already has its emails.

## What was tried

| Question | Result |
|---|---|
| Does the engine take several documents? | Yes. With a fake model, `run_analysis(documents={...})` ended normally with four PDFs, listed and read by the Bilan agent, without any change. The Interne agent has no tool to read a dropped document. Two files with the same name: the second replaces the first, without a message |
| Do several documents fit in a request? | Short ones, yes: the four PDFs, and the 24 emails, notes and sheets of the demo, are about 6,900 tokens in all. A long one, no: one report of 20 full pages is about 38,500 (estimate of `request_budget.py`). Echo allows 32,000 to the Interne and Benchmark agents: it is a setting (`config.py`), not the limit of the model |
| Is a search without a model enough? | Partly. On the 32 passages of `data/internal/`, a search by words (standard library) finds the right file among the first three for 13 of 15 questions, and in the first place for 7. It misses « un concurrent » for « un autre grossiste », and « contents » for « satisfaits » |
| Loading time | Five files of 20 pages: 1.7 s, 2 MB of memory for their text |

The 15 questions were written after reading the emails, which makes the search look better than it is. The
passages are short (400 characters on average): no long report was searched. The search by meaning already in Echo
([rag.py](../../backend/tools/rag.py)) was not measured, neither its answers nor the time to build an index: its model could not be
downloaded here.

## Effort

About two and a half days, as on the cards (DOS-02 two days, DOS-03 half a day), plus one more trial with the real model.
The cards count neither the choice of the balance sheet nor the text files: some time to add (to validate).

| Part | What changes |
|---|---|
| API and session | the upload takes one PDF as a raw body; `AnalysisSession` has one name and one content (`document_name`, `start(name, data)`) |
| Balance sheet | one file has to be chosen among several: by the user, or the only one with a table that Echo reads |
| Search | one index per session, next to the one of the demo data, and a tool that searches it; deleted with the session. The texts must be cut into short passages: the search model reads only the first 128 tokens of each (`rag.py`) |
| Screen | drop zone (it refuses a second file today), list of the files. The line « Document analysé » already takes several names |
| Other formats | emails and notes are not PDF files: text files at least |

## Risks

- **Two balance sheets**: figures of two years or of two companies in one report. Every figure already carries its file, but
  the indicators must come from one file only.
- **More untrusted text**: one trapped file among ten is harder to see. The rules exist (document content is data, figures are
  computed by the code); the tests would have to be written again with several files.
- **The promise of 24 hours** (QUA-05): the index is one more copy to delete.
- **Cost**: each file read adds tokens to every following call of the agent.
- **Time**: it touches the upload, the session and the report, which other open branches change too.

## Go, when?

When the branches of January are merged and the demo is stable. First version: PDF and text files, ten files at most, the balance
sheet chosen by the user, the search by meaning of `rag.py` on an index of its own (to validate: not measured here).

A smaller version is possible without an index: short files only, read whole with the two tools that exist (`lister_documents`,
`lire_document`), and a limit on their total size.
