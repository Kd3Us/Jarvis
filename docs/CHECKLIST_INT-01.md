# Checklist INT-01: from the PDF to the report, on real data

Checked on 2026-12-27, on the real React screen, with the demo company (`data/bilan.pdf`, Sorvenac
Distribution, fictitious) and the real sector ratios. **21 points out of 21 passed**; point 21 passes with a
limit, noted below. What was built and why: [DECISIONS.md, D36](DECISIONS.md).

## How it was checked

- **Two real analyses**, NAF code `46.39B` typed, `LLM_MODEL=deepseek-ai/DeepSeek-V4.1-Flash-1017`, real models
  and real network. No. 1 showed two defects, fixed since (see the end). **No. 2 ran on the final code**: the
  evidence below comes from it, unless another source is named.
- **Failures of the reading (point 17)**: same screen and same API, with a simulated model, because a real
  failure cannot be ordered.
- **To do it again**: start the API and the screen ([DEMO.md](DEMO.md), « 15 minutes before »), then follow the
  table. The sentences change from one analysis to the next; the figures do not.

## The path

| # | What must be true | Result | Evidence |
|---|---|---|---|
| 1 | The PDF is dropped, the NAF code typed, the analysis starts | Passed | `data/bilan.pdf` dropped on the page, `46.39B` accepted, « Analyse en cours » shown |
| 2 | The screen says what Echo does, from real events | Passed | In order: « Je relève les montants de votre bilan… » (1 s), « Je lis votre bilan et calcule vos ratios financiers… » (5 s), « Je consulte les données internes… » (16 s), « Je compare avec les entreprises de votre secteur… » (27 s), « Je rédige les priorités… » (30 s); done at 43 s, five finished steps listed |
| 3 | The analysis is complete, without alert | Passed | No error, no « Analyse partielle », 23 findings |
| 4 | The fall of the gross margin is said | Passed | 20,00 % this year against 25,00 % last year (−5 points), in « Ce qui va mal » and in the synthesis |
| 5 | The margins are compared to the sector | Passed | Gross margin 20,00 % against a median of 20,44 % (−0,44 point); net margin 0,44 % against 3,13 % (−2,69 points, under the first quartile). Class 4639, exercice 2021, CA 2M-10M, 162 companies |
| 6 | Each computed figure can be traced | Passed | 12 Bilan findings « Calculé »: formula, amounts used, label and page of the PDF |
| 7 | The figures are right, computed again by hand from the PDF | Passed | (7 200 000 − 5 760 000) / 7 200 000 = 20 %; (6 000 000 − 4 500 000) / 6 000 000 = 25 %; 1 945 800 / 1 550 300 = 1,26; 1 588 800 / 7 200 000 × 365 = 80,54 days |
| 8 | No indicator is both in « Ce qui va bien » and in « Ce qui va mal » | Passed | Findings and synthesis compared indicator by indicator |
| 9 | The numbers are easy to read | Passed | All the texts sent to the screen searched: no « vs », no « EUR », no « ratio » after a number, no decimal point (the NAF code aside) |
| 10 | No file name in a sentence | Passed | Same search: no `.md`, `.csv` or `.json`; the sources still name the files |
| 11 | No action is written twice | Passed | 5 different actions, all from the Synthèse |
| 12 | The fictitious data is marked and kept out of the synthesis | Passed | 4 internal findings with the « Fictif » badge (set by the code), none quoted in the synthesis (asked by the prompt, not guaranteed) |
| 13 | The limits are said | Passed | NAF code typed and not checked, ratios of the exercice 2021, data more than 2 years old, fictitious data |
| 14 | No report before a human approval | Passed | Download refused before (403). After « Approuver et générer », the report has the 23 findings, their figures, the synthesis and the limits |
| 15 | A saved analysis comes back whole | Passed | Saved then loaded: same findings, synthesis and limits; the approval is asked again |
| 16 | The chat answers from the report | Passed | The first suggested question gives 20,00 % against 25,00 % and the median 20,44 % |
| 17 | A failed reading never loses the analysis | Passed | Model unavailable, then PDF without a table: the analysis ends, « Limites » say « Tableaux du bilan non exploités (…) » with the cause. Scanned PDF: refused at upload, « Ce PDF ne contient pas de texte lisible. », previous results kept |
| 18 | Usable with the keyboard and on a phone | Passed | Tabs with the arrows, detail, glossary and extra sources with Enter, glossary and chat closed with Escape, focus visible; no page overflow at 375 px |
| 19 | The cost is known | Passed | 18 calls, 91 912 tokens, 42 s, about $0.036 (extraction: 1 call, $0.002) at the [Together prices](https://www.together.ai/pricing) of the day |
| 20 | Each computed finding shows its plain label and its explanation, and the glossary opens | Passed | 12 out of 12; every glossary button opened and closed |
| 21 | On the English screen, the numbers are in English format, or the limit is noted | Passed, limit noted | Analysis no. 1: « 20% », « 0.9% », « €395,500 », « 80.54 days », « 7,200,000 ». **Limit**: the sentences and the figures sent as text (Benchmark, internal data) stay in French |

## Also covered by automated tests

| Points | Tests |
|---|---|
| 1 to 6, 11, 13 to 15 | `jarvis_tests/test_end_to_end_integration.py`, `jarvis_tests/test_result_v2.py` |
| 4, 5, 8, 11 | `jarvis_tests/test_finding_rules.py` |
| 9, 10 | `jarvis_tests/test_readable_text.py` |
| 12, the marking only | `jarvis_tests/test_fictitious_guard.py` |
| 17 | `jarvis_tests/test_balance_sheet_reader.py`, `jarvis_tests/test_end_to_end_integration.py` |
| 2, 20, 21 | `frontend/tests/components/screen-contract.test.tsx`, `frontend/tests/unit/report-figure-text.test.ts` |

## Defects found by the first real analysis, fixed before the second

- The gross margin was in both sections: « bon » for the Benchmark, although under the median. The side now
  comes from the median.
- An internal finding listed 52 sources. The screen now shows the first six, then « Voir les N autres
  sources ».

## Not checked here

- Another balance sheet than the demo one: only the demo PDF was analysed for real, with the model named above. It is
  the default one since [D64](decisions/D64-default-model.md); `Qwen/Qwen4-Max`, the default of that day, was not tried.
- The Streamlit screen: it does not read the balance sheet (D36).
- More than one browser.
