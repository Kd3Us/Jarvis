# Your data in Echo: what is kept, where, for how long, and what is sent

Ticket QUA-05, decision [D46](decisions/D46-retention.md), written on 2026-12-28. This page is about the React screen and
its API; the two older Streamlit screens are in [Limits](#limits). The short version is on the welcome screen, just above
the button that sends the document (`GET /api/privacy`).

**In short**

- Echo keeps the data in memory, **24 hours at most**, then deletes it. It writes nothing on the disk.
- **The text of the balance sheet leaves the computer**: it is sent to the provider of the models, whose rules apply.
- **With the default model, the promise probably stops at the door of Echo**: see
  [below](#make-the-promise-true-at-the-provider-too). To be settled by the project lead, in the account of the provider.
- Echo is a student project: use a fictitious balance sheet.

## What Echo keeps

| What | Where | Until |
|---|---|---|
| The PDF | Memory of the API | The end of the analysis. With the ticket UX-04, which opens its pages from the report: the same hour as its text |
| Its text, the analysis, the decisions | Memory of the API | **24 hours after they arrived**, or before: the next analysis, a loaded analysis, the stop of Echo |
| The chat, 10 exchanges at most | Memory of the API | The same hour (a question does not extend it), or « Nouvelle conversation » |
| The analysis shown on the screen | Memory of the tab of the browser | The same hour: the screen forgets it, and says so |
| A SIREN lookup: number, activity code, legal form, headcount, region (no name) | Memory of the API | 24 hours after the lookup |
| Temporary files | Folder of the system. Echo writes none today | Deleted after use; one left by a crash, after 24 hours |
| Logs | Console | Durations, sizes, model names and error codes only: no text, no question, no figure of the company |
| An image attached to a question (ticket REV-02) | Memory of the tab of the browser. The API never keeps it | Until the user removes it, « Nouvelle conversation », another analysis, the same hour, or the tab is closed or loaded again. What Echo read in it stays with the chat |
| The language of the screen | Browser (`localStorage`) | Until the user clears it |
| The report and the saved analysis | Where the user downloads them | They belong to the user: Echo keeps no copy |

`ECHO_RETENTION_HOURS` in the `.env` can only make these delays shorter. Under the time of an analysis (a few minutes), the
result is deleted as soon as it is ready. The sector figures are public and are not concerned.

## What is sent outside

| To | What | When |
|---|---|---|
| The provider of the text models: Together AI, or Groq with `LLM_PROVIDER=groq` | The text and the name of the PDF, the findings and figures, the questions and the last 3 exchanges of the chat | During the analysis, and for each question |
| The same provider, for an image (ticket REV-02) | The image, drawn again and made smaller by the browser (its hidden place and date do not leave), and the last 3 questions about images with their answers | With each question, while it is attached |
| Together AI, for the voice (tickets VOI-01 to VOI-05) | The recording, or the text to read aloud | When the user dictates or listens to an answer |
| recherche-entreprises.api.gouv.fr (public service) | The SIREN or SIRET typed by the user, or the SIREN read in the PDF | With the « Rechercher » button; also during the analysis, unless a NAF code is typed or the PDF says that the company is fictitious |
| data.economie.gouv.fr (public service) | The activity class (4 digits) | For the comparison with the sector |
| huggingface.co | Nothing about the user: Echo downloads its search model, then asks if it has changed | Each time Echo loads this model, unless `ECHO_EMBEDDINGS_OFFLINE=1` |

## What the providers keep

Their own documentation, read on 2026-12-28:

| Provider | By default | What can be changed |
|---|---|---|
| Together AI | A new organization starts with **zero data retention**: prompts and answers are not stored. When « Prompt storage » is on, they are, for a time the page does not give, and can be used to improve the product. Training on them is a separate choice, off at the start. Technical caches made from the prompts can last 24 hours. | An administrator changes « Prompt storage » in the privacy settings of the organization. Turning it off also turns off the « passthrough » models. |
| The company behind a « passthrough » model | Together passes the prompts and the answers on to it, and its own rules apply. | These models need « Prompt storage » on. |
| Groq | Inference requests are not kept, except logs of 30 days at most to repair a failure or look into an abuse. Data is stored in the United States. | Any customer can ask for zero data retention in « Data Controls ». |

Pages: Together [privacy](https://docs.together.ai/docs/administration/privacy),
[zero data retention](https://docs.together.ai/docs/administration/zero-data-retention),
[passthrough models](https://docs.together.ai/docs/serverless-models),
[caches](https://www.together.ai/blog/zero-data-retention); Groq [your data](https://console.groq.com/docs/your-data).

**An incident to know.** On 2026-11-21 Together
[announced](https://www.together.ai/blog/security-event-prompt-leakage-for-requests-in-june-and-july-of-2026) that an
outsider had downloaded samples of customer prompts it kept for its tests. They came from three models Echo does not
use, mostly on four days of June and July 2026. Together advises zero data retention for sensitive data.

## Make the promise true at the provider too

The default model of the agents, `Qwen/Qwen4-Max`, only accepts streamed requests
([announcement](https://www.together.ai/blog/qwen4-max)). The documentation of Together gives this as the rule of its
« passthrough » models. So this model is **probably** run by another company, « Prompt storage » is then on, and
Together keeps the prompts. No page says it for this model by name, and Together also runs other models of the same author
itself: only the settings of the account can confirm it.

What the project lead can do, in this order:

1. in the Together account, « Organization settings », « Privacy »: set « Prompt storage » to off;
2. run one analysis. If the calls answer 403 (« Accès refusé au modèle »), the model was a passthrough one: choose
   another one in the `.env`, for example `LLM_MODEL=deepseek-ai/DeepSeek-V4.1-Flash-1017`, already measured on two
   analyses (D36). The choice between the models is the subject of QUA-07;
3. turning the storage off only counts for the next requests. To remove what is already kept, use « Delete data » in the
   settings of the profile (up to 30 days);
4. until this is done, use only a fictitious balance sheet, as the screen says.

## Limits

- **The two Streamlit screens do not follow these rules.** They are kept as a fallback, for the demo data only. The
  analysis screen (`app.py`) keeps its result as long as its page is open, without this notice. The chat of the first
  part (`user_interface.py`) sends its text, its images and its recordings to Groq, whatever `LLM_PROVIDER` says.
- The « Lancer l'analyse » button of the toolbar, on the results screen, does not repeat the notice.
- The operating system can write a part of the memory on the disk by itself (swap, hibernation). Echo cannot prevent it.
- There is no account: whoever uses the computer sees the current analysis.
- This page describes what the program does. It is not a legal document: a real use, with the data of real companies or
  people, needs a review of the GDPR obligations. **To validate.**
