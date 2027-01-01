# D54. The simulation is arithmetic on the balance sheet, shown beside the real figures

Same format as [DECISIONS.md](../DECISIONS.md). Ticket UX-09.

- **Context**: the director wants to know what a price or a cost would change. A model must not compute it (D12), and a
  simulated figure must never be taken for a real one.
- **Choice**:
  - a route, `POST /api/simulate`, that computes again with the amounts read in the PDF. **No model is called**. The
    margins come from the indicator library of the report (DAT-04), so with no change the simulation gives the figures of
    the report;
  - four levers, in percent: selling price, quantities, purchase cost of the goods, other costs (external charges and
    staff). The screen goes to 30 %, the route accepts 50 %;
  - **the simulation stops at the operating income**. The tax under it would change too, with a rate that the balance
    sheet does not give: the final profit would be wrong;
  - on the screen, a folded panel under the tabs. The real and the simulated values are in two columns with their own
    name; the simulated one has a dashed line and a tint, so it is recognised in black and white too. On a phone the two
    margins stay in sight above the sliders;
  - the balance sheet stays in memory with the analysis: it is not served, not saved, and it goes away with it.
- **Consequence**: nothing in the report, the saved file, the chat or a printed page ever holds a simulated
  figure. The panel asks nothing to the server until it is opened, and one request when a slider stops. When the server
  refuses or does not answer, the simulated values leave the screen and the reason takes their place.
- **Tests (written first)**: `test_simulation.py` (figures computed by hand, missing and inconsistent lines, no model call,
  nothing changed), `tests/unit/simulation.test.ts`, `tests/components/simulation.test.tsx` and
  `simulation-app.test.tsx` (another analysis is loaded while the panel is open).
- **Limit**:
  - an analysis loaded from `analyse_echo.json`, the file that « Enregistrer l'analyse » gives until UX-06, cannot be simulated: it
    only has the lines behind its findings. A project file (D61) has them all, so it can;
  - « other costs » do not follow the quantities, and a price does not change the quantities by itself. It is written on
    the panel: a computation, not a forecast;
  - the ideas of the teacher about the simulation were known from a summary only: **to validate** against his notes.
- **Alternatives rejected**: computing on the screen (the formulas would exist twice, in two languages); one slider per
  line of the balance sheet (many sliders, named as in the accounts); letting the user type the new amounts (nothing
  would say what changed).
