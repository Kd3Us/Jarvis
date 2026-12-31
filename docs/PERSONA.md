# Persona and positioning (PRD-01)

Who Echo is for, and why this person would use it. Every statement about the product links to its evidence in
this repository. What nobody has checked with a real user is marked **to validate**.

## The persona

**Thomas Girard**, the main persona of the project. He is invented, not interviewed.

| | |
|---|---|
| Role | Director of a B2B distribution company, about 20 employees, Lyon, NAF 46.39B (food wholesale) |
| Finance and IT | Expert in neither; financial literacy 2 out of 5 |
| Time | Very little |
| Wants | Clear conclusions (good, bad, what to do), the source of each figure, a simple report for his bank, the last word before anything is sent |
| Fears | Invented figures, the protection of his data, a report sent without his consent |

The demo company, Sorvenac Distribution (fictitious), has this profile ([D34](DECISIONS.md)).

## The problem

His own balance sheet is not written for him. **His alternative is not a spreadsheet: it is to wait for his
accountant**, and to decide without an answer until then. How long he waits and what it costs him:
**to validate** with real directors.

## What Echo gives him

He drops the PDF and gets, in one to two minutes ([D18](DECISIONS.md), [D36](DECISIONS.md)), findings in
everyday French, sorted into « Ce qui va mal », « Ce qui va bien » and « Quoi faire ». Each fear has an answer,
and each answer has a limit:

| Fear | What answers it | What is not covered |
|---|---|---|
| Invented figures | The code, not the model, writes the value, the formula, the amounts and the page of an indicator; one click shows them ([D22](DECISIONS.md), [D27](DECISIONS.md), [D36](DECISIONS.md)). A number of a finding that matches nothing the code read is marked « sans source » ([D24](DECISIONS.md)) | The numbers of the summary and of the chat answers are not checked. A wrong number can match another value by chance. If the tables of the PDF cannot be read, the model gives the figures, and « Limites » say so |
| Data protection | The PDF is never written to disk, its text stays in memory, the logs hold no content ([D7](DECISIONS.md), [ARCHITECTURE.md §5.3](ARCHITECTURE.md)) | The text goes to an external provider ([D18](DECISIONS.md)), so only fictitious data today. Echo deletes everything after 24 hours; the provider applies its own rules ([PRIVACY.md](PRIVACY.md)) |
| Report sent without consent | Echo never sends the report to anyone, and the report does not exist before a click on « Approuver et générer »: the API refuses it ([D4](DECISIONS.md)) | Local use without account: Echo does not know who clicked |

## What is different

- **From waiting for the accountant**: an answer in minutes, in everyday words, with the origin of each computed
  indicator. Echo prepares that conversation and does not replace it: it certifies nothing and is not meant to
  give tax or legal advice.
- **From a general chatbot**: the indicators are computed by tested code, the margins are compared with real
  and dated sector data ([D32](DECISIONS.md), [D33](DECISIONS.md)), and the code writes the limits of each
  analysis ([D20](DECISIONS.md)).
- **From Excel**, the teacher's question. A finance director can build these ratios in Excel: it is more flexible
  and nothing leaves his computer. Thomas would first have to know which ratios matter, copy the lines without
  error, find the figures of his sector and interpret the result. Echo does these four steps from the PDF.
  Someone who masters Excel still gains three things: the reading of the PDF, the dated sector comparison and
  the trace of every computed indicator.

## Strengths, weaknesses, grey zones

**Strengths**
- Traceable indicators: on the last real analysis of the demo company, the 12 computed findings had their formula,
  amounts and page ([checklist](CHECKLIST_INT-01.md), point 6).
- An analysis says what it did not do: the « Limites » section is written by the code ([D20](DECISIONS.md)).
- The only action the agents can ask for, the export of the report, needs a human click ([D4](DECISIONS.md)).

**Weaknesses**
- Echo has only read our own fictitious balance sheets: the one of the demo with real models, and three other layouts with the
  code alone, except one trial with a real model ([EXTRACTION_MATRIX.md](EXTRACTION_MATRIX.md)). A scanned PDF is refused.
- The sentences are written by a model: they change from one analysis to the next ([D36](DECISIONS.md)), and
  exist in French only.
- The sector data is old (2021 for the demo sector, [D34](DECISIONS.md)), and only the two margins are compared.
- The internal data (customers, e-mails) is invented and used for the demo only: Thomas cannot connect his own.
- Thomas cannot install it alone: Echo runs on one computer, needs Python, Node.js and a provider key, and each
  analysis costs credits. One analysis at a time, no account.

**Grey zones**
- Price: €39 a month is a proposal ([COST_MODEL.md](COST_MODEL.md)). Whether he would pay it: **to validate**.
- Who answers for a decision taken after a wrong sentence: **to validate**, no legal advice was taken.
- Whether his bank accepts this report as a basis for discussion: **to validate**.
- Voice, meant for a director with no time to read: it worked in our own trial, but its errors on figures and names are not measured, and
  no director has used it (tickets VOI-01 to VOI-06, then VOI-08): **to validate**.

## Other personas: later paths, not mixed in

| Persona | What would have to exist first |
|---|---|
| Finance director | Several years and entities, export to a spreadsheet, choice of the ratios |
| Consulting firm | Many clients side by side, access rights, its own report template |
| Salesperson preparing a visit | A view of a prospect from public data only, without its balance sheet |

## Sources

- Persona, wants and fears: team backlog of 2026-12-19 and its tickets PRD-01 and UX-10. The persona sheet itself
  is an image kept outside the repository: **to validate** that this page does not contradict it.
- Product: [DECISIONS.md](DECISIONS.md), [ARCHITECTURE.md](ARCHITECTURE.md), [CHECKLIST_INT-01.md](CHECKLIST_INT-01.md).
- No user interview and no market study exists in the project, so none is quoted.
