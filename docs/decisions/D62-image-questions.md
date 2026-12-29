# D62. A question about an image: a separate call, which does not know the analysis

Same format as [DECISIONS.md](../DECISIONS.md). Ticket REV-02, decided by the project lead on 2026-12-28: do the image step in a simple
version (sending, resizing, answer of the model), and **the figures of the balance sheet never come from an image**.

- **Context**: step 5 of the subject asks for a photo and a question about it, with two choices to justify: the size of the image
  and what is kept in the history ([CONFORMITY_REVIEW.md](../CONFORMITY_REVIEW.md), G4). A model that reads images can be wrong about a
  digit, and nothing in the text of its answer shows it. Echo promises the opposite for the balance sheet: every amount is read by the
  code, with its page (D22, D36).
- **Choice: the image and the analysis never meet.**
  - A button of the chat attaches an image. While it is attached, the questions go to `POST /api/analysis/chat/image` and to the model
    of the `image` role. The screen says so above the field: « Vos questions portent sur cette image, et non sur l'analyse ».
  - This model receives its instructions, the last questions about images, the question and the image. Not the analysis, not the text of
    the PDF, no tool.
  - Its answers are marked in the memory of the chat, and the code leaves them out of what the model of the chat receives. So a figure
    read in an image reaches neither the chat about the analysis, nor a finding, nor the report.
  - The code adds to each answer that a model read it, that it can be wrong, and that it does not change the analysis.
- **Choice: the size. The browser draws the image again, 2,048 pixels at most, in JPEG**, before it leaves the computer.
  - Large enough, we think, for a receipt or a part of a page. **For a whole A4 page, probably not**: Together says that it cuts an image in 4 tiles
    of 560 pixels at most ([documentation](https://docs.together.ai/docs/inference/vision/overview.md), read on 2026-12-28), so the model
    may see the page at about 96 dots per inch. In the trials of ticket DAT-10, a reading program read scans of that size badly. A photo
    taken closer is the remedy. What our model really sees is not measured.
  - Not more expensive: all the images over 1,120 pixels on both sides are billed the same, 6,404 tokens.
  - Lighter: a photo of 8.5 MB became 0.8 MB in our trial, so a photo over 5 MB is accepted. The API refuses more than 4 MB, the limit
    of its contract since the beginning.
  - More private: what a photo hides (the place, the date, the phone) disappears.
  - The subject suggests Pillow, on the server. In the browser there is no dependency to add, and the server never opens a file that may
    be a trap: it checks its type, its first bytes and its size, then passes it on.
- **Choice: the history. One image only, the one attached now.** Earlier questions and answers (three at most) are sent as text, with
  « [image envoyée précédemment] » in the place of their image. The image itself stays in the page of the browser and comes with every
  question: the user does not attach it again, and the API keeps nothing of it, in memory, on the disk or in the logs. Sending every
  image again would cost up to 6,404 tokens for each, at every question.
- **Models**: `deepseek-ai/DeepSeek-V4.1-Flash-1017` on Together, already chosen and tried on a balance sheet by the team (D18);
  `qwen/qwen3.8-27b` on Groq, which reads images ([documentation](https://console.groq.com/docs/vision), read on 2026-12-28) and already
  did in the chat of part 1. No fallback model for an image: it may only read text, and would answer without seeing it. Limit of the
  answer: `LLM_MAX_TOKENS_IMAGE`.
  The first one is also the default model of the chat if our account still refuses Qwen4-Max (decision of 2026-12-28, ticket QUA-07):
  one model then does both, and the calls stay separate.
- **Consequence**: whatever is written in an image, the analysis is the same before and after, no export is asked for or approved. The
  photo of a balance sheet is an image like the others: the answer can quote its amounts, with the reminder every time, and none of them
  enters the analysis. Agreed by the project lead on 2026-12-28.
- **Tests (written first)**: `test_image_chat.py`, `test_api_image.py`, `image-size.test.ts`, `image-question.test.tsx`. In a real
  browser, with a fake model: a photo of 12 megapixels stored on its side, with a GPS position, arrives upright, 1536 × 2048, without it.
- **Limits**:
  - **No result with a real model is recorded.** To write down: the total of a real receipt, its small print, a photo over 5 MB, a second question about
    the same image. How a provider refuses an image is not known either: we wait for a 400, 413, 415 or 422.
  - **A first try is not checked yet.** On 2026-12-29 the project lead asked about the photo of a receipt: the chat answered, but one price
    does not fit the subtotal. Nothing says yet whether the photo, its size once reduced or the model is at fault.
  - The answer can be wrong, and the user is the only check. An order written in an image can change the words of this answer,
    and of the next ones about images, nothing else.
  - The chat about the analysis does not know what was said about an image: a question that mixes the two gets no good answer.
  - The conversation keeps ten exchanges in all: after eight questions about images, the chat has forgotten the older ones about the
    analysis, as after eight other questions. An exported project (UX-05) does not hold the questions about images.
  - The answer comes in one piece, not word by word. The cost of a question is not measured. A chat needs a finished analysis: so does
    a question about an image. HEIC photos (iPhone) are refused with a message by the browsers that cannot open them.
  - The image leaves the computer: it goes to the provider of the models. The screen says it, and so does the privacy page (ticket QUA-05).
- **Alternatives rejected**: reading a balance sheet from a photo (D22: the amounts would be those of a model); giving the image to the
  chat of the analysis (its answers would mix figures with a source and figures without); keeping the image on the server (one more
  thing to delete after 24 hours, ticket QUA-05).
