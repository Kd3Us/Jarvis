# D69. Three defects of a real report: 365 days, no target on the sector, readable thousands

Same format as [DECISIONS.md](../DECISIONS.md). Ticket UX-13, asked by the project lead on 2026-12-29 after reading a real report. Completes D25,
D33 and D36.

- **Context**: with a balance sheet, the figures of the Bilan come from the code, but the actions are written by the Synthèse. In a real report:
  - an action wrote a formula « × 360 ». The code counts 365 days (D25). The agent does not see the formula of the code, and wrote its own;
  - the last action set a target on the median of the sector and asked to set this reference aside. The code ends each comparison with a
    reserve on this median (D33): the agent had made an action of it;
  - « 395500 € » in the PDF. The separator was there, but in French the browser writes a thin space (U+202F) that none of our fonts has. Taken
    from another font, it can hardly be seen on paper.
- **Choice**:
  - **the prompt asks for no formula, and the code checks it once per analysis**: with a balance sheet, a call that holds an action on 360 days is
    refused. The agent is told that Echo counts 365, and asked to send its actions again without this formula nor its figures. If it insists,
    or sends nothing else, its actions are recorded as they were: a formula is not worth an analysis without actions;
  - **the agents no longer read the reserve**, and the prompt asks for no target on the median of the sector: its data are old (2021 for the
    demo) and its formula is deduced, so it is there to compare. The user still reads the reserve at the end of each comparison;
  - **the figures of the findings, of their detail and of the simulation** go through one function
    ([format.ts](../../frontend/src/report/format.ts)), which writes a no-break space (U+00A0) that the fonts have. The sentences already had an
    ordinary space.
- **Consequence**: no figure of the Bilan nor of the Benchmark changes. One more call to the model when an action counts 360 days. The Synthèse and
  the orchestrator read a shorter comparison with the sector.
- **Limit**:
  - the exact sentences of this report are not in the repository: the tests use sentences written from their description. **Not tried with a real
    model**;
  - an agent that insists keeps its « × 360 ». Only the actions are checked: neither a sentence of the Bilan nor the final answer, which repeats the
    actions. Some ways to write it are not seen (« une année de 360 jours »), and a few others are asked again for nothing (« 12 × 360 g »);
  - nothing in the code stops a target on the sector: only the prompt asks for none. This choice is ours, to validate;
  - without a balance sheet, the calculations are those of the model: the code asks nothing;
  - an analysis saved before this change keeps its sentences.
- **Alternatives rejected**: the prompt alone for the 360 days; changing the sentences in the code (tried first: 365 beside a result counted on
  360 is a false calculation, and removing a clause broke other sentences); leaving the contradictory action out (good ones left too, and an agent
  that had written only this one ended in « Analyse partielle »); refusing until the agent gives in (the same end); another font (three to
  change, for one character).
- **Tests (written first)**: `test_report_defects.py`, `report-format.test.ts`. The PDF was printed in Chrome before and after.
