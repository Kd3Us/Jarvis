# The slides of the defense (PRD-05)

[echo_defense.pptx](echo_defense.pptx): 14 slides, then 5 annexes for the questions. In French. The notes of each slide say how long it
takes, what to say, where its facts come from and what to check before the day.

**To confirm**: the language, the time allowed and who presents. The course subject gives none of them.

## Plan and time

The times are a first guess: **nobody has timed them**, and the ticket asks for a timed run. The texts to say aloud hold about 700
words, less than five minutes at a normal speed: the rest is for showing, and for breathing.

| Slide | What it says | Time | Source |
|---|---|---|---|
| 1. Title | Echo reads a balance sheet and explains it | 0:20 | |
| 2. The user | A director who waits for his accountant, and his three fears | 0:50 | [PERSONA.md](../PERSONA.md) |
| 3. The product | One PDF, three answers in about two minutes | 0:50 | [D36](../DECISIONS.md) |
| 4. The rule | The model writes the sentences, the code computes the figures | 1:00 | [ARCHITECTURE.md](../ARCHITECTURE.md), 5.1 and 5.2 |
| 5. The agents | Who delegates to whom, with which tools | 1:20 | [ARCHITECTURE.md](../ARCHITECTURE.md), 1 and 4 |
| 6. Safety | No report without a click, no action won by a trap, 24 hours, the keys | 1:10 | [INJECTION_TESTS.md](../INJECTION_TESTS.md), [PRIVACY.md](../PRIVACY.md) |
| 7. Demo | The script of the demo, in five steps | 5:00 | [DEMO.md](../DEMO.md) |
| 8. The teacher's questions | Six questions that changed the product | 1:00 | [DEFENSE_QUESTIONS.md](../DEFENSE_QUESTIONS.md) |
| 9. What did not work | Four failures, with their figures | 1:10 | D9, [D45](../decisions/D45-injection-tests.md), [D57](../decisions/D57-balance-sheet-layouts.md), [D65](../decisions/D65-last-answer-limit.md) |
| 10. The model | Why this one, and the rule that will decide | 0:50 | D18, D36, [D50](../decisions/D50-model-benchmark.md), [D64](../decisions/D64-default-model.md) |
| 11. The price | €39 a month, beside what exists and what it costs us | 0:50 | [COST_MODEL.md](../COST_MODEL.md) |
| 12. The limits | Six limits, said before the question | 0:40 | [PERSONA.md](../PERSONA.md), [EXTRACTION_MATRIX.md](../EXTRACTION_MATRIX.md) |
| 13. Roadmap | Account balances, invoices, scaling, scanned documents, ontology | 1:00 | Q11, Q12, Q21 and Q33 of [DEFENSE_QUESTIONS.md](../DEFENSE_QUESTIONS.md), [D58](../decisions/D58-scanned-documents.md), [D60](../decisions/D60-linked-notes.md) |
| 14. Questions | | 0:20 | |
| **Total** | | **16:20** | |

- **15 minutes**: leave out 11 and 12 (14:50).
- **10 minutes**: 1, 4, 5, 6, the demo, 9 and 14 (10:20, or 8:35 with the next point).
- **To save 1:45**: from 1:00 to 2:45, the script of the demo explains the architecture, which slides 4 to 6 have just said. Start the
  analysis just before slide 4 and come back to it after slide 6.
- Annexes: the grading grid and where its proof is, the 80 days of receivables, the tests, the data, the cost of each profile.

## Before the defense

- Merge `develop` into `main`: the link of slide 14 opens `main`, which has neither the last code nor the last documents.
- Slide 1: add the names.
- Slide 4: once DAT-14 is merged, add that the code also corrects a figure put on the wrong side.
- Slide 5: once DAT-13 is merged, the Interne agent works for the file of the demo only.
- Slide 8: try a real SIREN after 6 January, when the directory changes its codes ([D63](../decisions/D63-naf-2025.md)).
- Slide 10: put the result of the paid comparison (QUA-07) in the place of the rule, when there is one.
- Slide 13: the order is a proposal.
- Annex 15 names `docs/PROMPTS_AND_FAILURES.md`: it comes with PRD-07.
- Annex 17: count the tests again on the day.
- Annex 18: check « Prompt storage » on the page of the Together account, or leave out the last line.
- The pictures were taken on 2026-12-29 on commit `c29c398`, with the balance sheet of the demo and **scripted agents**: the sentences
  that can be read on them are those the code writes. A picture of a real analysis can replace the one of slide 3.

## How it was made

Every text, box and chart can be changed in PowerPoint; the pictures of the screen and the icons are images. Most colours are those of the
application ([tokens.css](../../frontend/src/styles/tokens.css)). It was checked in LibreOffice, not yet opened in PowerPoint.
