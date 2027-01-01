# D53. The suggested questions are chosen by rules, from what the report says

Same format as [DECISIONS.md](../DECISIONS.md). Ticket UX-07.

- **Context**: the chat suggested the same three questions for every company. One of them asked for a comparison with the
  sector even when there was none.
- **Choice**: the screen chooses up to three questions from the findings, in this order
  ([questions.ts](../../frontend/src/report/questions.ts)):
  1. two problems at most. First « more sales, but a bad margin », which links two findings (only when the sales really
     rise and no margin goes well), then one question per bad indicator, with its figure; under zero, it is called a loss.
     What the director can act on comes first: the money that waits or is missing, then what the company earns, then its
     debts. Without any known indicator (tables not read), the first problem is quoted instead, when it is short;
  2. the comparison with the sector, only if there is one, and worded after its result;
  3. the actions, only if there are some;
  4. if there is room: another problem, a strong point, a short finding quoted, what could not be checked, a summary.
- **Rules**: a question only speaks of something that the report says. Nothing on the fictitious internal data, and the
  figure of last year is never given as the one of this year. The questions are in the words of the director, not of the
  accountant (UX-10).
- **Consequence**: no model call, no wait and no cost. The same analysis always gives the same questions. The demo company
  gets « Mes ventes augmentent de 20 %, mais ma marge va mal : pourquoi ? » first: the demo script changes with it.
- **Tests (written first)**: `tests/unit/questions.test.ts` (which questions, for which findings) and
  `tests/components/suggested-questions.test.tsx` (on the screen, a click sends nothing).
- **Limit**: no answer of a real model to these questions is recorded. The order of the indicators was set while writing the code:
  **to validate** by the team. On the English screen the questions are in English and the answers in French, as before; a
  figure that an old analysis gives as text stays in French too.
- **Alternatives rejected**: questions written by the model (one more call, a wait, and a question could have no answer in
  the report); new suggestions after each answer (more text on the screen, for another ticket if it is missed).
