# D55. The viewer of the browser shows the page, a copy of the PDF carries the highlight

Same format as [DECISIONS.md](../DECISIONS.md). Ticket UX-04. Amends D7: the PDF itself is now kept with its text.

- **Context**: a figure of the balance sheet gives its page and its line, as text. To check it, the user had to find the
  file, the page and the line himself. The project has no library that draws a PDF, and no new dependency is allowed.
- **Choice**:
  - the source of an amount is a button. It opens the PDF over the report, **in the viewer of the browser**, at the cited
    page and at the height of the line;
  - the line and its amount are highlighted **in a copy** made by the API (`pypdf`, already there): two annotations, on
    top of the page. The PDF of the user is never changed, and a protected PDF is never copied;
  - the line is found with its label and its amount, both as the extraction read them. **Never a guess**: a label that is
    not on the page, or that is there twice with nothing to tell the lines apart, opens the page without a highlight, and
    the window says which line to look for;
  - the PDF stays in the memory of the API, in the same object as its text, so that whatever deletes the text (a new
    analysis, a loaded one, the 24 hours of QUA-05) deletes the PDF too. It is never written, never in the saved file.
- **When the PDF is no longer there**: the sources of a loaded analysis are plain texts, as before. If the PDF disappears
  while the report is on the screen, the window gives the page and the line to look for in the user's own file.
- **Tests (written first)**: `test_cited_page.py` (the 37 lines of the demo balance sheet, on their two amounts, against
  the positions in its drawing instructions; other ways to write a table; the copy; the route) and
  `tests/components/cited-page.test.tsx`.
- **Limit**:
  - tried in Chrome 159 only. The address also carries what the viewer of Firefox reads; Safari and Edge were not tried;
  - many phones have no viewer in the page: the window then gives a link to the PDF;
  - the width of the letters is that of Helvetica and Arial: with another font, the highlight of the amount can be a
    little too long or too short;
  - an amount written after several spaces (the « accounting » format of a spreadsheet, exported by LibreOffice), or after
    another text without a move of its own, has no known place: its line is highlighted, not the amount;
  - of a label on two lines, only the line of its amounts is highlighted; a text turned on its side is not: the page only;
  - a copy reads every object of the file: a PDF whose compressed objects unpack to more than 5 MB is shown as it is;
  - once the user has clicked inside the PDF, Escape goes to the viewer: « Fermer » closes the window.
- **Alternatives rejected**: a library that draws PDF pages (new dependency); a picture of the page made by the API (none
  of the installed libraries can); the PDF in a new tab only (the report is no longer in front of the user, and a PDF that
  is gone would show an error page); searching the label in the viewer (only Firefox can).
