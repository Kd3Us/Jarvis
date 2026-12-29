# D58. Scanned documents: refused, reading them is on the roadmap

Report of a spike, kept with the decisions ([DECISIONS.md](../DECISIONS.md)). Ticket DAT-10, tried on 2026-12-28.
**Decided by the project lead on 2026-12-28: a scan that already holds a text is refused too, with a clear message.** The rest of the
recommendation (reading scans after the defence) stays a proposal. Only the refusal is in the code.

- **Question**: can Echo promise to read a scan or the photo of a balance sheet?
- **Recommendation**: **no-go for the defence, go for the roadmap, scans before photos**. A clean scan is readable with a free
  program that runs on the user's computer; a photo gives 19 of the 45 indicators only. It needs a new dependency, a rule against
  misread digits, and trials on real scans.
- **Until then**, a scan is refused when it is uploaded, with or without a text in it, and no figure is given: see
  « [Refusing a scan that holds a text](#refusing-a-scan-that-holds-a-text) ».

## What was tried

The accounts of one fictitious company in four layouts (the demo and the three of DAT-03, 8 pages), turned into images of four
qualities, then read by two free OCR programs (they turn the picture of a text into text) on this computer, without any network.
Their words were given to the reading rules of Echo, unchanged (those of DAT-03, to merge first). 316 values; from the original PDFs,
Echo reads 305 of them and computes 45 indicators.

| Image | Tesseract 5.3.4, French | RapidOCR 1.4.4, with its own models |
|---|---|---|
| clean scan, 300 dpi | **301 right**, 15 not read, 0 wrong; 45 indicators | 264 right, 48 not read, 4 wrong; 11 indicators |
| office scan, 200 dpi, turned by 0.7°, grain, JPEG | **303 right**, 13 not read, 0 wrong; 45 indicators | 270 right, 42 not read, 4 wrong; no indicator |
| photo with a phone: perspective, shadow, blur | 246 right, 70 not read, 0 wrong; 19 indicators | 252 right, 61 not read, 3 wrong; 12 indicators |
| poor scan, 100 dpi, black and white | 31 right, 281 not read, **4 wrong**; no indicator | 155 right, 152 not read, **9 wrong**; 7 indicators |
| Time for a page (two processor cores) | about 1 second | about 5 seconds |

Of these 24 wrong values, 10 are amounts. Two come from an amount printed on two lines, of which one was lost (the reserves of the
booklet, on the poor scan); the others from digits misread or lost (« 80 000 » for « 50 000 », « 620 000 » for « 820 000 »). The 14
others are the name of the company, 13 times, most often with its spaces lost, and one date. No indicator was wrong.

There were 32 before the rule of DAT-03 on amounts printed on several lines. It refuses eight wrong amounts more, all of the booklet
read by RapidOCR: « - 40 000 », the variation of stock, given for 5 760 000 of purchases, or social charges for the staff costs.

RapidOCR was tried with the models it comes with, made for Chinese and English, not with a French one. It never writes « € », and
loses many spaces and accents: in 11 of its 16 files Echo then does not find the unit of the amounts, and computes nothing. Another
model could change this column (to validate).

- **The image has to be cleaned first** (even light, straight lines: a few lines of code with OpenCV). Without it, Tesseract
  gives 4 right amounts and **23 wrong ones** on the photo, an amount taken from the line above for example.
- **The consistency checks (DAT-02) are not enough**: they stopped 6 of the 10 wrong amounts of the table, and none of the 25
  read without cleaning. A sum with an unread line cannot be checked.
- **A rule that would protect**: an amount of a scan counts only if a total printed in the document confirms it. On the same
  images it lets **no wrong amount** through. With Tesseract it keeps 248 of 282 right amounts of the clean scan and 38 of the 45
  indicators; for the photo, 179 of 229 amounts and 18 indicators.
- **A scan that already has a text layer** (some scanning apps add one) used to be accepted. With the layer that Tesseract writes, on
  the 16 files, the code read no amount, so it computed nothing. But the analysis went on (D36): the Bilan agent read this text by itself,
  with its errors. On the poor scan it got « 620 000 » for « 820 000 », and nothing stopped it. This is why these files are now refused.

## Refusing a scan that holds a text

The check ([scanned_pdf.py](../../backend/tools/scanned_pdf.py), called by `load_document`, so by both screens) looks at what a reader sees
on a page, not at the name of a program. It follows the drawing operations of the page with pypdf; no picture is decoded.

- A page is refused when pictures cover at least a third of it **and** most of its letters, more than 100, cannot be seen: invisible,
  transparent, or painted under a picture that is surely opaque. This is how Tesseract and OCRmyPDF write their text.
- A file whose pages are all pictures, with fewer than 100 letters in sight on each (the name of a scanning application, a page number),
  is refused too.
- One such page is enough to refuse the file. The message names the pages, says why, and asks for the original PDF, or for the same file
  without these pages.
- **In doubt, the page is accepted**: refusing a good balance sheet would be worse. A picture that is cut out, see-through, put at an angle, or in a
  layer that can be switched off hides nothing for this check. A page too long to follow (200,000 operations or 4 MB for the file), or that
  cannot be read, is accepted, and the logs say so.

**A normal PDF with pictures passes**, because its letters stay in sight: a logo, even cut out of a larger picture, a full-page background, a
watermark or a stamp over the text, a big chart, a cover page with a photo.

| Tried on 2026-12-28 | Files | Result |
|---|---|---|
| Normal PDFs: Chrome 82, LibreOffice 41, wkhtmltopdf 9, LaTeX 4, qpdf 2, made by hand 15, `data/bilan.pdf`, three layouts of DAT-03 | 157 | 152 accepted, 5 refused |
| Scans: read by Tesseract (32 pages of this spike, alone and put together) 48, by OCRmyPDF 4, a picture without text 1, made by hand 13 | 66 | 62 refused, 4 accepted |

The 5 normal ones are refused rightly: in two, a picture or a transparency really hides the text; in three, the program had left the text
out or turned the table into a picture, so there is no text to read.

- **Tests (written first)**: `test_scanned_text.py`, with a real page read by Tesseract (`fixtures/scan_tesseract.pdf`).
- **Scans that still pass**. The 4 of the table, made by hand: the picture is a pattern, or is written inside the page; it is cut into more than
  50 strips painted over an ordinary text; the text is used to cut the picture. Three others, tried apart: something else is drawn on the page
  through a mask or as many small shapes; the pictures of the page have fewer than 200,000 pixels in all; the page comes after a page too long
  to follow.
- **Limits**: no scan from a real scanner or phone was tried, only simulated ones. A program that replaces the picture by letters it draws
  again (« ClearScan » of Acrobat) leaves nothing to detect. A page that is a picture without any text, among normal pages, is still
  ignored in silence. The place of a text is the one of its first letter.
- **Alternatives rejected**: accept it and say it on the report (the figures would be used all the same); look for the name of the program in
  the file (easy to miss, and a normal PDF can go through one of them).

## Cost

| | OCR on the computer | Vision model (not tried: paid) |
|---|---|---|
| Price | free | about $0.002 a page (estimate below) |
| Privacy | the picture stays on the computer; the text read from it goes to the model, as for any PDF today | the picture of the whole page goes to a third party |
| To install | Tesseract: a program on every computer, with its French file. RapidOCR: Python packages. Both need OpenCV to clean the image: about 290 of the 500 MB of the trial | nothing |
| Who writes the amounts | the code reads digits and their place | the model writes them, against D22 |

Estimate for the model: Together bills a picture as 4 tiles of 1,601 tokens at most ([documentation](https://docs.together.ai/docs/inference/vision/overview.md)),
and a price tracker gives $0.18 and $0.68 per million tokens for Qwen3-VL-8B ([source](https://computeprices.com/providers/together-ai/models/qwen3-vl-8b), 30 September 2026);
1,500 tokens of answer assumed. **To check** before using it. The same page says that a picture is cut in 2 × 2 tiles of 560 pixels
at most: an A4 page sent whole would be seen at about 96 dpi. This is close to our poor scan, but ours was also in black and white:
what a model reads at this size is not known. Sent in four pieces, the page would be seen at about 190 dpi, for about $0.006.

## Limits of this test

- The scans are **simulated** from clean PDFs: no fold, no stamp, no handwriting, no real scanner. The first real one is easy to make:
  print `data/bilan.pdf`, scan it, take a photo of it.
- One company and one font: the same figures come back in the four layouts.
- No model chose the lines: a comparison of the labels did, letter by letter.
- No tax return, which Echo does not read as a PDF either (DAT-03).

## If the answer is go, after the defence

About three days (estimate of this spike): accept these files at the upload (`load_document` refuses scans, and two of
the four photos are over its 5 MB, [documents.py](../../backend/agents/documents.py)); replace `read_lines`
([pdf_lines.py](../../backend/extraction/pdf_lines.py)) for the pages without text, keep the rest of the extraction; the rule of the confirmed
amounts; a « document scanné, chiffres à vérifier » mention on the report; trials on ten real scans, with the agreement of their
owners.
