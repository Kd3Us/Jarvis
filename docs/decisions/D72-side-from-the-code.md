# D72. Good or bad, rise or fall: the code has the last word on a computed indicator

Same format as [DECISIONS.md](../DECISIONS.md). Ticket DAT-14. Completes D22 (figures by the code) and D36 (required findings), and makes
one exception to D24, which never rewrites the text of a finding.

- **Context**: with a balance sheet, the code computes the value of an indicator, and the model writes the sentence and says if it is good
  or bad. The table of its prompt gives the favourable direction of eleven indicators, but nothing checked the answer: « bon », « hausse de
  5,00 points » was accepted for a gross margin of 20 % after 25 %. Found by reading the code, never seen with the real model. A director
  would have read the opposite of his figures, with a right formula under it.
- **Choice** ([finding_rules.py](../../backend/agents/finding_rules.py), `judged_items`), in the analysis of the application (D36):
  - the code compares the side of the finding with the evolution of the figure and the risk threshold, as in the table of the prompt. A
    figure that does not move is « bon », as in the findings that the code adds (D36) and in step 4 of the prompt, although its step 3 can be
    read the other way;
  - it also reads the words next to the figure of the evolution: « hausse de 5 points », « +5 points » or « 5 points de plus » cannot
    describe a fall of 5 points;
  - when one of the two is wrong, **the sentence of the code takes the place of the one of the model**: « Le taux de marge brute est de
    20,00 % cette année, contre 25,00 % l'année précédente : baisse de 5,00 points. » No call to the model, no question to the user;
  - a finding that agrees with the figures keeps the words of the model;
  - a finding on the year before takes the side of the indicator too: « bon » for the 25 % of last year, alone, hid the fall;
  - the short summary that the Bilan writes beside its findings is not passed on to the orchestrator when one of them was corrected: it
    can say the same mistake;
  - **a loss is an exception**: the table only looks at the evolution, so a loss that shrinks is « bon ». If the model calls it « mauvais »,
    its side stays. It can be more severe than the table on a negative figure, never less.
- **Why not refuse the finding**, as for the comparison with the sector? The Bilan sends about twelve findings at once. A refusal loses them
  all, and costs a whole new answer.
- **Consequence**:
  - the eleven indicators have their side from the figures. The twelfth, supplier debts in days, has no favourable direction;
  - the log says `finding_corrected`, with the indicator and the reason, without any figure: one search shows how often the code
    corrected the model. The technical trace still counts the sides that the model sent;
  - the benchmark of the models ([D50](D50-model-benchmark.md)) does not use this rule (`corrects_findings` is off by default). It measures
    the model alone: corrected, every model would get its sides right.
- **Tests (written first)**: `test_side_from_the_code.py`: the table of the code and the one of the prompt, the wrong side of each of the
  eleven indicators, 23 ways to write a rise for a fall and 13 a fall for a rise, the right sentences that must stay, losses, the year
  before, an agent called twice, the benchmark, and what the code cannot judge.
- **Limit**:
  - only the words next to the figure are read, from a closed list (`_WORDS`). Not seen, when the side is right: another word (« bondit de 5
    points »), « La marge brute est en hausse » without a figure, « Hausse du taux de marge brute de 5 points », a change in % of the figure,
    the two years the wrong way round, a wrong cause. The figures under the sentence are the right ones;
  - a right sentence can be replaced: « Le taux rattrape sa baisse de 5 points de l'année précédente », « l'année précédente, il avait 5
    points de plus ». The sentence of the code is right too;
  - with a negative figure (this year or the year before), a sentence that says « perte », « perd », « déficit », « insuffisant » or « besoin »
    is not read: « la perte diminue » is a margin that rises;
  - no correction without a year before (except under the risk threshold), when the PDF could not be read by the code (Streamlit, or a
    failed reading), nor in an analysis saved before this rule;
  - the orchestrator writes its answer from the corrected findings: its own words are not checked;
  - not tried with a real model.
- **Alternatives rejected**: keep the words of the model and change the side only (« La marge brute reste solide » under « Ce qui va mal »);
  the sentence of the code for every indicator (the same words in every report).
