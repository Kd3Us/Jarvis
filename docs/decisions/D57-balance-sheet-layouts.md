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
- **Choice 3, one line of a split amount is never the amount**, in
  [split_amounts.py](../../backend/extraction/split_amounts.py). The booklet prints « Achats de marchandises » and « Variation
  de stock »: the purchases consumed are their sum, and no gross margin was expected from it. In a real trial of the project
  lead (2026-12-28) the model pointed at the first line only, 4 times out of 4: 19.44 % instead of 20 %. The consistency
  checks could say nothing, because the staff costs are split too and the total of the charges could not be checked. The code
  now looks for these lines itself, by the numbers of the accounts or the usual words, **whatever the model answers**:
  - purchases and a variation of stock, several purchases, or wages and social charges: the amount is ambiguous, with these
    lines as candidates. No gross margin, no days of stock, no days of suppliers. Two lines go together when they are close
    (four lines apart at most) or when no result is printed between them: below the net income, a cash flow table has a
    « Variation des stocks » of its own. The stocks printed above the turnover are left out too: they belong to a balance sheet
    or to a cash flow table;
  - one line is accepted, the one that prints their sum (« Coût d'achat des marchandises vendues »). The code checks the sum,
    and with a variation of stock the label must say it too: 5,760 = 5,800 - 40, but 5,800 = 5,760 + 40 as well. « Charges de
    personnel » may be more than the wages and the social charges: it counts other lines, a bonus for example;
  - the two other amounts of the booklet that are split, tangible assets and reserves, have no such rule: when one line is
    missing, their printed total does not match and the checks (DAT-02) say so, if the other lines of this total are read. No
    indicator uses them.
- **What does not change**: the model still sees no amount and answers line numbers only; the code never chooses between two
  numbers, and never gives an amount that it added up. The request sent for `data/bilan.pdf` is the same, character for character.
- **Tests (written first)**: `test_split_amounts.py`: with the booklet, every possible answer for the purchases (each line,
  each pair of lines, nothing, anything else) gives no margin; the words, the sums and the counter-examples; every word and every
  condition of this code was changed in turn (457 changes): a test fails, except for one change that gives the same result.
  `test_layout_variants.py`: each rule alone with its counter-examples (every condition of `columns.py` was removed in turn: a
  test fails each time), the matrix, the known failures, 40 random layouts.
  One existing test changed its example of an unknown column: « Budget » instead of « Variation », which is now a known one.
- **Limit**: listed in [EXTRACTION_MATRIX.md](../EXTRACTION_MATRIX.md#what-is-still-not-read). The two that matter most for a
  real company: **the tax return is not read**, and an amount printed as two lines is not added up, so a booklet that prints
  « Achats » and « Variation de stock » gives no gross margin. A few tables are
  [still read wrongly](../EXTRACTION_MATRIX.md#what-can-still-be-read-wrongly): 13 of the 9,040 drawn to deceive the reading,
  183 before. Not measured yet: the real model on every field of the three layouts.
- **Limit of choice 3**: it knows the usual words, not all of them (the cases that remain are in the same list), and it refuses a
  right line rather than give a doubtful one. It covers the amounts that the code reads. If the balance sheet itself is not read
  (the same booklet without « Présentés en euros », for example), the Bilan agent works on the text and can still calculate 19.44 %
  by itself, and so can the chat.
- **Alternatives rejected**: let the code add the lines up (a variation of stock is printed with one sign or the other, and a
  third line may have another name); ask the model in the prompt to give every line (it can still forget one); give the page
  to a vision model (it would read the amounts, which D22 leaves to the code); let the model say which column is N (a wrong
  answer would shift every amount of the table).
- **To propose, not done here**: let the model answer the lines to add up, the code adding them and checking the total printed
  by the document. It changes the prompt, so the demo would have to be tried again with the real model.
