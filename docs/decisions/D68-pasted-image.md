# D68. Ctrl+V attaches the image of the clipboard, and a text stays a text

Same format as [DECISIONS.md](../DECISIONS.md). Ticket UX-12, asked by the project lead on 2026-12-29. Completes D62.

- **Context**: a question about a screenshot needed a file saved first, then chosen with the button of the chat.
- **Choice**:
  - Ctrl+V anywhere in the panel attaches the image, by the same path as the button: drawn again and made smaller, shown above the field with
    « Retirer » and the sentence on the outside service. Nothing leaves before the question;
  - **when the clipboard also holds a text, the text is pasted and the image is left out.** A spreadsheet copies its cells with their picture:
    the user wants the words in his question. The name of a copied file is not a text;
  - like the button, it does nothing while an answer is on its way. A file that is not an image is left to the browser;
  - the button says so when the mouse is over it.
- **Consequence**: an image already attached is replaced, as with the button. A capture has no name of its own: Chrome calls it « image.png ».
- **Tests (written first)**: `image-question.test.tsx`. Tried in Chrome with the real clipboard, filled by a script: an image alone, an image with
  its HTML as a page gives it, cells with their picture, and a paste after a click in the text of the panel. **Then tried and validated by the
  project lead, on 2026-12-31.**
- **Limit**:
  - what was pasted in this trial is not recorded. **The cells of a real spreadsheet and a real copied file: to validate**, if they were not
    part of it;
  - Firefox and Safari were not tried;
  - of several images, only the first one is attached. An image whose type the browser does not know (some HEIC) does nothing;
  - an image pasted by mistake goes with the next question, unless the user removes it: it is shown above the field for that.
- **Alternatives rejected**: listening to the whole page (the panel does not hide it, and a paste in another field is not for the chat);
  dropping an image on the panel (not asked for: the drop zone of the page is for the balance sheet); a window asking « text or image? ».
