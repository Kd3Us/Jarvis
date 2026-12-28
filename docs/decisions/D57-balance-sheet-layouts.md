# D57. A balance sheet is read by its columns, whatever the document, and the limits are measured

Same format as [DECISIONS.md](../DECISIONS.md). Ticket DAT-03. Completes the extraction of DAT-01.

- **Context**: the extraction had only been tried on `data/bilan.pdf`, whose generator is in the repository. The accounts of
  the same company, printed in three other ways, gave 51, 6 and 0 right values out of 79: « € » after an amount or a
  percentage in a column was enough to lose a line. No value was wrong there, but other tables showed that amounts could be
  given to the wrong year: in a spreadsheet whose N-1 column is empty, for example, the amounts of N were given as N-1.
- **Choice 1, a measure kept in the repository**: [layout_pdfs.py](../../jarvis_tests/layout_pdfs.py) draws the documents,
  [extraction_matrix.py](../../jarvis_tests/extraction_matrix.py) compares every value, and
  [EXTRACTION_MATRIX.md](../EXTRACTION_MATRIX.md) holds the result, which a test compares with a new measure. The code and the
  model are measured apart: without a model, a reader points at the right line; `--model` runs the real one.
- **Choice 2, six reading rules**, in [columns.py](../../backend/extraction/columns.py),
  [tables.py](../../backend/extraction/tables.py) and [amounts.py](../../backend/extraction/amounts.py):
  1. a currency printed after an amount is not part of the number (« 12 000 € », « (23 000 €) », « - € »). Printed after every
     amount, it states the unit like « Montants en euros » does. Two different statements are ambiguous, as before, and a line in
     another unit than the document is not read;
  2. a percentage is never an amount; « Variation », « Écart », « Évolution » and « % » columns are never a year;
  3. titles on two lines: « Brut, Amort., Net, Net » under or above the closing dates. The k-th « Net » is the k-th year, only
     if there are as many of them;
  4. two tables side by side are read one after the other, only if both name the same years;
  5. the columns of amounts are found from **all the lines of the table**, then named: the first column goes with the first
     title and so on, if there are as many and all are placed the same way; else a column takes the title above it. In doubt, a
     column has no year and its lines are ambiguous: an amount is never given to a year by elimination. A dash before an amount
     is a nil amount only if the document prints its minus signs in one piece;
  6. « 12,000 » is refused: twelve in French, twelve thousand in English. It was read as twelve. So is a number of eleven
     digits: two amounts read as one.
- **What does not change**: the model still sees no amount and answers line numbers only; the code never chooses between two
  numbers. The request sent for `data/bilan.pdf` is the same, character for character.
- **Tests (written first)**: `test_layout_variants.py`: each rule alone with its counter-examples (every condition of
  `columns.py` was removed in turn: a test fails each time), the matrix, the known failures, 40 random layouts. One existing test changed its example of an unknown column: « Budget » instead of « Variation »,
  which is now a known one.
- **Limit**: listed in [EXTRACTION_MATRIX.md](../EXTRACTION_MATRIX.md#what-is-still-not-read). The two that matter most for a real
  company: **the tax return is not read**, and an amount printed as two lines is not added up, so a booklet that prints
  « Achats » and « Variation de stock » gives no gross margin. A few tables are
  [still read wrongly](../EXTRACTION_MATRIX.md#what-can-still-be-read-wrongly): 13 of the 9,040 drawn to deceive the reading, 183
  before. Not measured yet: the real model on the three layouts.
- **Alternatives rejected**: give the page to a vision model (it would read the amounts, which D22 leaves to the code); let the
  model say which column is N (a wrong answer would shift every amount of the table).
- **To propose, not done here**: let the model answer the lines to add up, the code adding them and checking the total printed by the
  document. It changes the prompt, so the demo would have to be tried again with the real model.
