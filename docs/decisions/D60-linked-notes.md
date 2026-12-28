# D60. Notes with links: no knowledge graph for now, the notes are too few to need one

Report of a spike, kept with the decisions ([DECISIONS.md](../DECISIONS.md)). Ticket KG-01, tried on 2026-12-28, no code kept.
**Proposed by the spike, to validate by the project lead.**

- **Question**: do notes with `[[links]]` and a tool that follows them help the agents to explain the figures?
- **Recommendation**: **no-go for KG-02, KG-03 and KG-04**. They stay on the roadmap, to look at again when the notes no
  longer fit in one or two tool results: one holds about 13 notes of this length, the test has 11.

## What was tried

Eleven notes: the seven ratios of [interpretation_ratios.md](../../data/internal/interpretation_ratios.md), the discount
policy, and three new ones (cash and overdraft, working capital, supplier days). 24 links written by hand. A tool of about ten lines
gives a note, then the notes it links to, each one once.

Eight questions a manager could ask, each one needing two or three notes (« Mes ventes montent et je suis à découvert,
pourquoi ? » needs growth, customer days and cash). The first notes are found by a search by words, without a model.

| What the agent receives | Needed notes found | Questions with all their notes | Notes sent | Tokens (estimate) |
|---|---|---|---|---|
| the 3 best notes of the search | 15 of 20 | 3 of 8 | 3 | 350 |
| the best notes of the search, 6 at most | 18 of 20 | 6 of 8 | 5.1 | 620 |
| the best note and its links | 13 of 20 | 4 of 8 | 3 | 380 |
| the 3 best notes and their links | **20 of 20** | **8 of 8** | 6.1 | 750 |
| all the notes, no search, no link | **20 of 20** | **8 of 8** | 11 | 1,230 |

- **The links help, but less than the first line says**: 8 complete questions instead of 3, for twice as many notes. With about as
  many notes and no link, the search alone completes 6 of 8 (its 6 best notes), or 7 of 8 (every note that shares a word with the
  question: 5.4 notes, 640 tokens).
- **At this size, sending everything does as well**, without the lines « Voir aussi », useless in that case: the 11 notes are then
  about 3,250 characters once written as a tool result, under its limit of 4,000 (`MAX_TOOL_RESULT_CHARS`), and 1,100 tokens of the
  32,000 of a request. With these lines they are about 4,080: the end would be cut. Following the links already sends half of them.
- **From when would it pay?** Not measured. One tool result is full at about 13 notes of this length. After that, two results or the
  search alone come before a graph. A whole request, with nothing else in it, would hold about 280 notes. Echo has seven ratios on
  its sheet and twelve indicators in its code.

## Why not now

- **Value**: probably no difference for the user on the twelve indicators (to validate: no real model was called). The graph view
  (KG-04) would draw links that the detail of a finding already gives in words: formula, figures used, sources.
- **Effort on the cards**: two days (KG-02), two days (KG-03), one day (KG-04), before a freeze on 5 January (date to
  validate).
- **Risks**: a renamed note breaks its links in silence (a test would be needed); one more source of figures and rules next to the
  tested code of the indicators; links between the findings of a session (KG-03) are one more thing to delete after 24 hours.

## Limits of this test

- The notes, the links and the questions were written by the same person: the links are probably better than real ones.
- No real model was called: the test says which notes arrive, not whether the answer is better.
- KG-03 and KG-04 (links between the findings of one analysis) were not tried. Their no-go comes from the time left, and from the
  board: they wait for KG-02.
- The notes were sent whole. The search of Echo cuts a passage at 300 characters: 3 of the 11 notes are longer.
- The search by meaning of [rag.py](../../backend/tools/rag.py) was not measured (its model could not be downloaded here).

## To do instead, if the explanations of the agents are too thin

Give the agent the whole sheet of ratios in one tool result, with the discount policy and the three new notes: no graph, no new
screen, half a day (estimate of this spike). It is 3,750 to 3,950 characters for a limit of 4,000: one more note and the end is cut.
Not done here: it changes what the agents read, so the demo would have to be tried again with the real model.
