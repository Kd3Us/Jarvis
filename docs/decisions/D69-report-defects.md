# D69. Three defects of a real report: 365 days, no action on the median of the sector, readable thousands

Same format as [DECISIONS.md](../DECISIONS.md). Ticket UX-13, asked by the project lead on 2026-12-29 after reading a real report. Completes D25,
D33 and D36.

- **Context**: with a balance sheet, the figures of the Bilan come from the code, but the Synthèse writes the actions. In the report of
  2026-12-29 (demo company, class 46.39B):
  - an action on late payments had good figures (80,54 days against 40,75, so 785 040 €: the code counts 365 days, D25), and beside them, in
    its field `formule`, « … / Chiffre d'affaires net × 360 ». The agent does not see the formula of the code and wrote its own;
  - the last action set « un objectif de marge nette au moins égal à la médiane du secteur (3,13 %, exercice 2021) », then asked to « écarter la
    référence sectorielle tant que le code NAF n'est pas vérifié auprès de Sirene ». The agent read the median, the reserve that the code
    writes under each comparison (D33) and the origin of the NAF code, and had made an action of the three;
  - « 395500 € » in the PDF. The separator was there, but in French the browser writes a thin space (U+202F) that none of our fonts has. Taken
    from another font, it can hardly be seen on paper.
- **Choice** ([action_rules.py](../../backend/agents/action_rules.py)):
  - **no action aims at the median of the sector** (decision of the project lead): its data are old (2021) and its formula is deduced, so it is
    there to compare, in the findings. First, **the Synthèse reads the comparison without its figures**. The mission that the orchestrator
    gives it has none either. So it knows on which side the company is, and has no median to copy. Neither of them reads the reserve or the
    origin of the NAF code any more: both stay in the finding, for the reader;
  - **an action keeps no formula written by a model**: the calculation is in the finding;
  - then **the code reads each action**. One that speaks of the comparison with the sector, or that counts on 360 days, is left out. **Only
    this one**: the other findings of the call are recorded. The Synthèse reads which one and why, and can send another, for instance on the
    figures of the year before;
  - **« Quoi faire » in the final answer** is written by the orchestrator, which reads the median for « Ce qui va mal ». When this section
    breaks one of these rules, the code puts the recorded actions there, with their sources;
  - **the figures of the findings, of their detail and of the simulation** go through one function
    ([format.ts](../../frontend/src/report/format.ts)), which writes a no-break space (U+00A0) that the fonts have. The sentences already had an
    ordinary space.
- **Consequence**: no figure of the Bilan nor of the Benchmark changes. A comparison with the sector can still give an action (« revoir les
  prix d'achat »), without a target on it.
- **Limit**:
  - **not tried with a real model**: the tests send the two real actions word for word, with scripted models;
  - **words cannot cover everything**. On 224 ways to aim at the sector written by a reviewer, 42 are not seen, mostly a rounded median (« viser
    3 % »), and the market, the wholesalers or the competitors in the place of the sector. On 144 good actions of a wholesaler, seven are left out
    for nothing (« l'objectif de marge de chaque commercial sur son secteur »). The words were chosen on these lists: expect less on real
    sentences;
  - an agent that only sends actions on the sector ends without any action, and the analysis is said to be partial. Without any recorded
    action, a « Quoi faire » that breaks a rule becomes « Aucun constat sourcé. »;
  - a finding that is not an action keeps its comparison and its formula, and the chat can still speak of the median;
  - an analysis saved before this change keeps its sentences.
- **Alternatives rejected**: the prompt alone (it asks for the same thing, nothing guarantees it); hiding the whole comparison from the Synthèse
  (a margin that is stable but low would get no action); changing the sentences in the code (tried first: 365 beside a result counted on 360
  is a false calculation, and removing a clause broke other sentences); refusing the whole call (tried next: the good actions had to be sent
  again, or were lost); another font (three to change, for one character).
- **Tests (written first)**: `test_report_defects.py`, `report-format.test.ts`. The PDF was printed in Chrome before and after.
