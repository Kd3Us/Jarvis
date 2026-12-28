# D58. Scanned documents: on the roadmap, not promised

Report of a spike, kept with the decisions ([DECISIONS.md](../DECISIONS.md)). Ticket DAT-10, tried on 2026-12-28, no code kept.
**Proposed by the spike, to validate by the project lead.**

- **Question**: can Echo promise to read a scan or the photo of a balance sheet?
- **Recommendation**: **no-go for the defence, go for the roadmap, scans before photos**. A clean scan is readable with a free
  program that runs on the user's computer; a photo gives 25 of the 45 indicators only. It needs a new dependency, a rule against
  misread digits, and trials on real scans.
- **Until then**, a PDF made of images only is refused with a message, and no figure is given. **A scan that already has a text layer is
  not refused, and this is a risk today**: see below.

## What was tried

The accounts of one fictitious company in four layouts (the demo and the three of DAT-03, 8 pages), turned into images of four
qualities, then read by two free OCR programs (they turn the picture of a text into text) on this computer, without any network.
Their words were given to the reading rules of Echo, unchanged (those of DAT-03, to merge first). 316 values; from the original PDFs,
Echo reads 305 of them and computes 45 indicators.

| Image | Tesseract 5.3.4, French | RapidOCR 1.4.4, with its own models |
|---|---|---|
| clean scan, 300 dpi | **301 right**, 15 not read, 0 wrong; 45 indicators | 273 right, 36 not read, 7 wrong; 11 indicators |
| office scan, 200 dpi, turned by 0.7°, grain, JPEG | **303 right**, 13 not read, 0 wrong; 45 indicators | 277 right, 32 not read, 7 wrong; no indicator |
| photo with a phone: perspective, shadow, blur | 250 right, 66 not read, 0 wrong; 25 indicators | 259 right, 50 not read, 7 wrong; 12 indicators |
| poor scan, 100 dpi, black and white | 31 right, 281 not read, **4 wrong**; no indicator | 157 right, 150 not read, **9 wrong**; 7 indicators |
| Time for a page (two processor cores) | about 1 second | about 5 seconds |

Of these 34 wrong values, 20 are amounts. Ten come from an amount printed on two lines, of which one was lost (« - 40 000 », the
variation of stock, for 5 760 000 of purchases); the others from digits misread or lost (« 80 000 » for « 50 000 », « 620 000 » for
« 820 000 »). The 14 others are the name of the company, 13 times, most often with its spaces lost, and one date. No indicator was wrong.

RapidOCR was tried with the models it comes with, made for Chinese and English, not with a French one. It never writes « € », and
loses many spaces and accents: in 11 of its 16 files Echo then does not find the unit of the amounts, and computes nothing. Another
model could change this column (to validate).

- **The image has to be cleaned first** (even light, straight lines: a few lines of code with OpenCV). Without it, Tesseract
  gives 4 right amounts and **29 wrong ones** on the photo, an amount taken from the line above for example.
- **The consistency checks (DAT-02) are not enough**: they stopped 8 of the 20 wrong amounts of the table, and none of the 34
  read without cleaning. A sum with an unread line cannot be checked.
- **A rule that would protect**: an amount of a scan counts only if a total printed in the document confirms it. On the same
  images it lets **no wrong amount** through. With Tesseract it keeps 248 of 282 right amounts of the clean scan and 38 of the 45
  indicators; for the photo, 183 of 231 amounts and 19 indicators.
- **A scan that already has a text layer** (some scanning apps add one) is not refused today. Tried with the layer that Tesseract
  writes, on the 16 files: the code reads no amount in it, so it computes nothing. But the analysis goes on (D36): the Bilan agent reads
  this text by itself, with its errors. On the poor scan it gets « 620 000 » for « 820 000 », and nothing stops it; « Limites » only say
  that the figures come from the reading of the agent. To decide before the defence: refuse these files too, or say it on the report.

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

About three days (estimate of this spike): accept these files at the upload (`load_document` refuses a PDF without text, and two of
the four photos are over its 5 MB, [documents.py](../../backend/agents/documents.py)); replace `read_lines`
([pdf_lines.py](../../backend/extraction/pdf_lines.py)) for the pages without text, keep the rest of the extraction; the rule of the confirmed
amounts; a « document scanné, chiffres à vérifier » mention on the report; trials on ten real scans, with the agreement of their
owners.
