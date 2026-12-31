# D49. The report for the bank is a page made for paper, printed by the browser, once the report is approved

Same format as [DECISIONS.md](../DECISIONS.md). Ticket UX-11.

- **Context**: the director wants to show a simple report to his bank. Echo exports nothing without an approval, and the
  approved report is a Markdown file, which a bank cannot read easily.
- **Choice**:
  - one page made for paper (A4), with the key figures of the last financial year and their page in the balance sheet,
    the summary, the comparison with the sector, the limits, and how the document was made;
  - **the print window of the browser makes the PDF**. Echo sends nothing and creates no file on the server;
  - **the button works once the report is approved**, like its download, and says why it does not before;
  - a page can always be printed from the menu of the browser. So **before the approval, or after a refusal, the paper
    only has the name of the document, its state and « Ce document est vide »**;
  - the state of the approval, « Analyse partielle » and « Contient des données fictives » are at the top of every page (the
    last one, since DAT-13, only when the document says itself that its company is invented: [D66](D66-demo-data.md));
  - the findings on the internal data (customers, contracts) are left out, and the paper says so: they are not for the
    bank.
- **Consequence**: when an analysis is shown, any print gives this report, whatever the tab. Its file is called
  « Rapport Echo - bilan - 2026-12-28 ». An analysis stopped by an error has no such report: the browser then prints the
  screen as it is.
- **Tests (written first)**: `tests/components/bank-report.test.tsx`: nothing sent, every state of the approval, nothing
  of the analysis without it, the mention of the fictitious data, the sources, no HTML from the analysis. The layout was
  checked on PDF files exported from Chrome: the demo company (two pages), a report of five pages, a long file name.
- **Limit**:
  - Firefox and Safari were not tried. The number of the page is written by Chrome 131 or later;
  - the name of the company and the year of its accounts are not on the report: the result of the analysis does not give
    them, only the name of the PDF;
  - if the model quotes an internal figure in its summary, it is printed: only the prompt forbids it
    ([ARCHITECTURE.md](../ARCHITECTURE.md), 5.2). To read again before giving the document;
  - « Contient des données fictives » is missing if the PDF says itself that its company is invented, without a SIREN: nothing
    in the result tells it. This is the case of the demo;
  - the print window can add the date and the name of the file at the top of each page. Chrome does it by default: it is
    an option of the browser.
- **Alternatives rejected**: a PDF made by the server or by a library (a new dependency, and a second layout to keep); the
  screen itself, printed (buttons, tabs, a page cut anywhere); the report printed before the approval with a warning on it
  (the rule « no report without an approval » would no longer be simple to explain).
