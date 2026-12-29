# Extraction matrix: the same accounts, four layouts (DAT-03)

Does Echo read a balance sheet, or only `data/bilan.pdf`? The accounts of the demo company were printed
in three other ways, and the extraction (DAT-01) was measured on each of them, value by value.

- 79 values per document: 37 lines for N and N-1, and what describes the document (name, currency, unit,
  two closing dates).
- **Right**: the amount, its unit, its page and its label. **Not read**: Echo says that the value is missing
  or ambiguous. **Wrong**: another value given as read.
- Two questions, never mixed. The **code** reads the amounts, the years and the unit: measured below without
  any model, by a reader that always points at the right line. The **model** finds which line is which
  field: only the real one can tell, see [With the real model](#with-the-real-model).

```powershell
.\.venv\Scripts\python.exe jarvis_tests\extraction_matrix.py           # the tables below, free
.\.venv\Scripts\python.exe jarvis_tests\extraction_matrix.py --write   # writes them in this file
```

A test compares this file with the measure: the two cannot differ.

## Result

The code alone, when the right line is pointed at:

<!-- code:summary -->
| Document | Right | Not read | Wrong | Indicators computed for N | Largest gap with the demo PDF |
| --- | --- | --- | --- | --- | --- |
| Demo PDF | 79 of 79 | 0 | 0 | 12 of 12 | none |
| Accountant's booklet | 69 of 79 | 10 | 0 | 9 of 12 | none |
| Owner's sheet, k€ | 78 of 79 | 1 | 0 | 12 of 12 | 0.13 % |
| Bank file | 79 of 79 | 0 | 0 | 12 of 12 | none |
<!-- /code:summary -->

Before this ticket, the same measure gave 51, 6 and 0 right values out of 79 for the three new layouts, with 4,
0 and 0 indicators: the extraction did depend on the layout. What had to change is in
[D57](decisions/D57-balance-sheet-layouts.md).

## The documents

Same company, same figures. Written by `jarvis_tests/layout_pdfs.py` (standard library), stored in
`jarvis_tests/fixtures/layouts/`.

| Document | What changes |
| --- | --- |
| Demo PDF, `data/bilan.pdf` | the reference: assets, liabilities, income statement; « N (2025) », « N-1 (2024) »; euros |
| `accountant_booklet.pdf` | income statement first, words of the French chart of accounts, cents, titles of the columns on two lines (« Brut, Amort., Net, Net » under the dates), four amounts split into two lines, a blank for a zero |
| `management_sheet.pdf` | one page, abbreviations (« Rés. expl. », « RCAI », « Découvert bq »), thousands of euros, 2024 before 2025, a column of variations, brackets for a loss, a dash for a zero, cash first |
| `bank_file.pdf` | landscape, liabilities and assets side by side, words of a bank (« Fonds propres », « Factures à encaisser »), « € » after each amount and no other mention of the unit, a column of note numbers |

Words shared with the demo PDF: 7 labels out of 37 in the booklet, none in the two others.

## Field by field

Right values out of the printed ones: two for a line (N and N-1), one for what describes the document. What is
not read is in bold.

<!-- code:fields -->
| Field | Demo PDF | Accountant's booklet | Owner's sheet, k€ | Bank file |
| --- | --- | --- | --- | --- |
| company_name | 1/1 | 1/1 | 1/1 | 1/1 |
| currency | 1/1 | 1/1 | 1/1 | 1/1 |
| unit_multiplier | 1/1 | 1/1 | 1/1 | 1/1 |
| fiscal_years.n | 1/1 | 1/1 | 1/1 | 1/1 |
| fiscal_years.n_minus_1 | 1/1 | **0/1** | 1/1 | 1/1 |
| immobilisations incorporelles | 2/2 | 2/2 | 2/2 | 2/2 |
| immobilisations corporelles nettes | 2/2 | **0/2** | 2/2 | 2/2 |
| immobilisations financières | 2/2 | 2/2 | 2/2 | 2/2 |
| total de l'actif immobilisé | 2/2 | 2/2 | 2/2 | 2/2 |
| stocks | 2/2 | 2/2 | 2/2 | 2/2 |
| créances clients | 2/2 | 2/2 | 2/2 | 2/2 |
| autres créances | 2/2 | 2/2 | 2/2 | 2/2 |
| trésorerie (disponibilités) | 2/2 | 2/2 | 2/2 | 2/2 |
| total de l'actif circulant | 2/2 | 2/2 | 2/2 | 2/2 |
| total de l'actif | 2/2 | 2/2 | 2/2 | 2/2 |
| capital social | 2/2 | 2/2 | 2/2 | 2/2 |
| réserves | 2/2 | **0/2** | 2/2 | 2/2 |
| résultat de l'exercice au bilan | 2/2 | 2/2 | 2/2 | 2/2 |
| total des capitaux propres | 2/2 | 2/2 | 2/2 | 2/2 |
| emprunts bancaires | 2/2 | 2/2 | 2/2 | 2/2 |
| découverts bancaires | 2/2 | **1/2** | **1/2** | 2/2 |
| dettes fournisseurs | 2/2 | 2/2 | 2/2 | 2/2 |
| dettes fiscales et sociales | 2/2 | 2/2 | 2/2 | 2/2 |
| autres dettes | 2/2 | 2/2 | 2/2 | 2/2 |
| total des dettes | 2/2 | 2/2 | 2/2 | 2/2 |
| total du passif | 2/2 | 2/2 | 2/2 | 2/2 |
| chiffre d'affaires | 2/2 | 2/2 | 2/2 | 2/2 |
| autres produits d'exploitation | 2/2 | 2/2 | 2/2 | 2/2 |
| total des produits d'exploitation | 2/2 | 2/2 | 2/2 | 2/2 |
| achats consommés | 2/2 | **0/2** | 2/2 | 2/2 |
| charges externes | 2/2 | 2/2 | 2/2 | 2/2 |
| impôts et taxes | 2/2 | 2/2 | 2/2 | 2/2 |
| salaires et charges sociales | 2/2 | **0/2** | 2/2 | 2/2 |
| dotations aux amortissements | 2/2 | 2/2 | 2/2 | 2/2 |
| total des charges d'exploitation | 2/2 | 2/2 | 2/2 | 2/2 |
| résultat d'exploitation | 2/2 | 2/2 | 2/2 | 2/2 |
| produits financiers | 2/2 | 2/2 | 2/2 | 2/2 |
| charges financières | 2/2 | 2/2 | 2/2 | 2/2 |
| résultat financier | 2/2 | 2/2 | 2/2 | 2/2 |
| résultat courant avant impôt | 2/2 | 2/2 | 2/2 | 2/2 |
| impôt sur les bénéfices | 2/2 | 2/2 | 2/2 | 2/2 |
| résultat net | 2/2 | 2/2 | 2/2 | 2/2 |
<!-- /code:fields -->

- **Booklet, 0/2**: tangible assets, reserves, purchases and staff costs are printed as two lines each
  (« Salaires et traitements », « Charges sociales »). Echo reads lines, it does not add them up: the value is
  ambiguous, so the gross margin, the days of stock and the days of suppliers are not computed. If the model points at one
  of the two lines only, the code refuses it for the purchases and the staff costs, whatever the line
  ([D57](decisions/D57-balance-sheet-layouts.md)); for the two others, which no indicator uses, the printed total does not match
  and Echo says so, if the other lines of this total are read.
- **Overdraft, 1/2**: it was zero in 2024, printed as a blank or a dash. Zero or not filled in? The document
  does not say, so the value is missing (CTR-01, rule 1).
- **Closing date of N-1, 0/1**: the booklet prints it only as the title of a column. No indicator uses it.

## With the real model

**Not measured yet.** Nobody but the owner of the key can run it: four paid calls, eight at most (an unreadable
answer is asked again once).

```powershell
.\.venv\Scripts\python.exe jarvis_tests\extraction_matrix.py --model --write
```

One thing is known. On 2026-12-28 the real model pointed at only one of the two lines of purchases of the booklet, 4 times out of
4, and the gross margin was 19.44 % instead of 20 %. The code now refuses such a line, so no margin is given.

The difference with the tables above is the share of the model: a line taken for another is counted « wrong »,
with how many of those the consistency checks (DAT-02) stop.

<!-- model:summary -->
Not measured yet.
<!-- /model:summary -->

<!-- model:fields -->
<!-- /model:fields -->

## What is still not read

Each line has a test in `jarvis_tests/test_layout_variants.py` or `jarvis_tests/test_split_amounts.py`, on a small imitation: no
real tax return and no real accounts were tried, none may be stored in this public repository.

| Document | What Echo does |
| --- | --- |
| Only one year is filled in, with short titles on the left and numbers on the right (first year of a company, in a spreadsheet) | Ambiguous: the amounts could be those of either year |
| Tax return (« liasse fiscale », forms 2050 to 2053): a letter code stands before each amount | No line is recognised. If there is no other table, Echo says so and gives no indicator |
| Simplified tax return (form 2033): a box number stands before each amount | Every line is ambiguous: no indicator |
| An amount printed on several lines | Ambiguous, see the booklet above. A line that prints their sum is read, if its name says that it counts the variation of stock (« Coût d'achat des marchandises vendues », « Achats consommés »; not « Total » alone) |
| Purchases in one line, with another line of purchases or a « Variation de stock » that does not add up to it (« Achats divers » in a note, for example) | Ambiguous, even if the first line is right: the document does not say it clearly enough |
| Titles of the columns printed on the first page of a table only | The lines of the next pages are ambiguous |
| Two tables side by side without a title above the labels of the second one (« PASSIF ») | Not read, or ambiguous |
| A label printed on two lines | The amount is read; its source shows only the part of the label beside the amounts |
| « 1.588.800 » or « 1,588,800 » | Not read. « 12,000 » is twelve in French and twelve thousand in English: refused too |
| Another currency than the euro | The unit is missing, so nothing is computed |
| « k€ » after some amounts only, or « en milliers » without « d'euros » | The unit is missing, so nothing is computed |
| « 45 € » on one line of a document in k€ | This line is not read |
| A minus sign printed at the left of the cell (« - &nbsp; &nbsp; 23 000,00 € », accounting format of a spreadsheet) | Ambiguous |
| A dash before an amount, when the document has no negative amount in one piece (« -23 000 », « (23) ») | Ambiguous: a nil amount, or the sign of the next one |
| A PDF that draws each line at once (cairo: some Linux programs) | Nearly nothing is read: its amounts are in no column |
| Scanned document | Refused with a message (DAT-10) |

Where an amount is not read, Echo says so and why; it does not guess.

## What can still be read wrongly

Tables were drawn at random, on purpose to deceive the reading: titles and numbers on the left, in the middle or on the right,
blanks, columns without a title, an empty year, notes. They were printed by our generator, Chrome, wkhtmltopdf and cairo. The
rules were written with 5,260 of them and 1,184 spreadsheets of LibreOffice, then measured on 9,040 others:

| On 9,040 tables never used to write the rules | Before (DAT-01) | Now |
| --- | --- | --- |
| Right amounts | 49,714 | 64,247 |
| Wrong amounts, given for a year that shows another one or nothing | 437, in 183 tables | **74, in 13 tables** |
| Not read | 73,454 | 58,987 |

Spreadsheets of LibreOffice: 786 wrong amounts before in the 1,184 used to write the rules, none now. A second reader then made
1,032 others to look for errors (first year, « Brut, Amort., Net », one year, notes on the right, side by side, minus signs
printed apart): 193 wrong before, none now, after a lost minus sign found that way was corrected.

The tables still read wrongly have one of these:

- a year without any amount **and** a column without a title beside it: a variation is then taken for the empty year;
- the number of a note against the amounts, in a column without a title: « 87 220 000 » is note 8 and 7 220 000 €;
- lines drawn at once (cairo).

Also possible, when the total of the charges cannot show it, because it is not printed or because another charge is not read either:

- one line of a split amount, when the other one does not say what it is with the usual words (« (Dé)stockage », or « Matières premières »,
  « Droits de douane », « Rabais obtenus » below « Achats de marchandises »), or when its words are printed without any space;
- the purchases before their variation of stock, when it is printed after a result, more than four lines below (« Résultat avant variation
  de stock »);
- the goods only, or the materials only, of a company that sells goods and also makes products, in a table of intermediate results: a
  margin stands between « Coût d'achat des marchandises vendues » and « Matières premières consommées ». Not when the document also
  prints the variation of stock;
- in thousands of euros, a line of purchases that is by chance the sum of its neighbours, both years: it is taken for their total.

Not changed by this ticket: a second table on the same page whose only title is « 31/12/2024 » (2024 is then the
most recent year of this table, so it is taken for N), or a table without titles under another one (it takes the titles above it).
The consistency checks (DAT-02) and the page shown with each figure are what remains against these.

## How far this can be trusted

- The four PDFs come from our own generator. The three new ones were also printed from HTML by Chrome 159,
  wkhtmltopdf and LibreOffice Calc: same amounts read. A PDF of real accounting software was not tried.
- 40 random layouts with their amounts on the right (order, titles, columns, form and size of the amounts) run with the
  tests. The 16,516 tables above were tried once while writing this, and are not in the repository; the smallest ones that
  were read wrongly are now tests.
- These tables are harder than real accounts: their share of wrong amounts is not the one of real documents, which is not known.
- The labels are plausible, not taken from a real document: to validate by an accountant.
