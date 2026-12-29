# D48. The dashboard draws only figures that the API delivers as values, with bars that are also written

Same format as [DECISIONS.md](../DECISIONS.md). Ticket UX-02.

- **Context**: the report is a list of sentences, and the ticket asks for the figures at a glance. The same rule must
  hold: every figure comes from a document or from the code.
- **Choice**:
  - a fifth tab (D26 had four), between « Quoi faire » and « Rapport final »: six key figures at most, one per
    indicator, then up to four charts;
  - **the screen reads the values of the findings and their lines** (`value` and `inputs`, CTR-02), never a number in a
    sentence. No new route and no change of the contract, so an analysis saved with its computed values (DAT-09) has
    its dashboard too; an older file has none;
  - **no partial total**: the sales need their two years, the short term its total and its four debts (one left out would
    make the bar too short). The margins and the days need two bars at least: one alone repeats its card;
  - each figure is written above its bar, and the bars are hidden from screen readers: nothing depends on a color, on a
    mouse or on the size of the screen;
  - a card leads to its finding, with its proof open.

| Chart | Why this form |
|---|---|
| Sales, last year and this year | Two amounts to compare: two bars from zero. Last year is gray, it is only the reference |
| What is left of the sales (gross, operating and net margin) | The same share after each step, on one scale: the drop is what matters |
| Short term: what is owned, what is owed | Two totals to compare, and the parts of the second one: two bars, the second cut in four |
| Customers, stock, suppliers, in days | Three balances turned into days, each with its own base (sales or purchases, written in its name): three bars |

- **Consequence**: the analysis of the demo company gives three charts, and a fourth when the model also records the
  stocks or the suppliers. The example of the contract (`analysis_v2.json`) gives one: it has one margin, no
  current ratio and one delay only.
- **Colors**: the four debts are told apart with the usual forms of color blindness (worst of all the pairs: 10.8, for a
  target of 8), and every color has a contrast of 3:1 or more on white. Checked by calculation, not by eye. A loss is
  red, but also written with its sign and drawn on the other side of zero.
- **Tests (written first)**: `tests/unit/dashboard.test.ts` (which figures, which charts, the length of the bars),
  `tests/components/dashboard.test.tsx` (the screen), with the figures the code computes for the demo company. One
  existing test changes with the new tab: the order of the tabs.
- **Limit**:
  - last year's margins and the median of the sector are not drawn: the API gives them inside sentences only. A next
    ticket could deliver them as values;
  - neither the currency nor the unit of the amounts (euros, thousands of euros) is in the findings: the lines are the
    printed values, so the charts write them as printed, without a currency, and say so;
  - the total of the four debts is added by the screen. It is the sum of the four amounts listed below it.
- **Alternatives rejected**: `recharts`, named by the ticket (a new dependency for bars that CSS can draw); pies and
  gauges (lengths compare better than angles); a chart of the receivables against the sector, as in the example of the
  contract (the two definitions differ, D33).
