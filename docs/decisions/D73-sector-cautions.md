# D73. Two cautions on the comparison with the sector: an unusual year, and the gross margin outside the resale of goods

Same format as [DECISIONS.md](../DECISIONS.md). Ticket BEN-07, agreed by the project lead on 2026-12-29. Completes D32 and D33.

- **Context**: the comparison could mislead a director with right figures. Read on 2026-12-29 in the public data (`ratios_inpi_bce_sectors`,
  the 408 classes that have a row in 2021, all sizes of company together):
  - **2021 is not a year like the others.** In 243 classes, the median of the net margin is above each of the four years before; in 12, under.
    For all companies it was between 3.42 and 3.61 %, then 4.77 %; for restaurants, between 2.25 and 3.31 %, then 9.54 %. In the class and the
    size of the demo company: 1.21 to 1.54 % from 2017 to 2020, then 3.13 %. Echo said that the data are old (D32), not that the year is
    unusual;
  - **outside the resale of goods, the gross margin of the source is not ours.** Hotels have 0.09 %, road hauliers 0.12 %, bakeries 3.24 %. In 246
    of these 333 classes it is even under the net margin, as if most companies had no expense. The source does not publish its formula: D33
    deduced it. In the 75 classes that resell goods, it goes from 7.31 to 56.45 % and is always over the net margin.
- **Choice: the finding says that the year is unusual**, first in the reserve that the code writes after the sentence of the model (D33):
  « Réserve : données de 2021, année inhabituelle (de 2017 à 2020, la médiane du secteur était entre 1,21 et 1,54 %) ; … »
  - The rule is on the data, no year is written in the code. A median is unusual when it is at least 0.5 point away from each of those of the
    years before, and further from them than they are from one another. The years before are those of the same class and the same band of
    revenue, just before and without a gap: three at least. An incomplete year does not count (D32).
  - Each of the two figures has the source of its own year, like any number of a finding (D24). They prove no other number: a gap of
    « 2 points » or a target of « 2 % » written by a model gets the same mark as before.
  - The tool does not give the medians of the other years to the Benchmark: the code writes them, with or without a balance sheet that it could
    read. Whoever reads the reserve reads them: the user, the chat, and an agent that is given the finding with its reserve (UX-13 takes it off).
- **Choice: the gross margin is compared for the companies that resell goods only**: divisions 45, 46 and 47 of the NAF, without the three
  activities that are paid for a service there: repair of cars (452), agents on commission (461) and tobacconists (4726, 13.47 % of gross margin
  and 16.92 % of net margin in the source).
  - For the others, the tool gives the net margin only, a finding on the gross margin is then not recorded, and « Limites » say « Marge brute
    non comparée au secteur : pour cette activité, les ratios de l'INPI ne la mesurent pas comme Echo. »
  - The code of this limit is the one of a class that the source does not have, `sector_class_missing`. The list of the codes is part of the
    project files that users keep: a new code would need a version 2 of their format ([D38](D38-project-file.md)).
  - When the net margin is missing too, nothing is left to compare. The analysis is complete all the same: silence is the right answer.
- **Consequence**: for the demo company (class 4639) the two margins, their medians, their gaps and their sides do not change. Only the
  reserve of the net margin is longer. Its 0.44 % would be under the medians of the years before too.
- **Limits**:
  - the two thresholds, three years and half a point, are ours. On the data above, the rule finds 2021 unusual for the net margin of 107 classes
    out of 408, and for the gross margin of 6 of the 75 that resell goods;
  - an unusual year hides the next one. Hotels were between -14.61 and 3.86 % in the four years before, so nothing is said of their 2021 (1.71 %);
  - « bon » or « mauvais » still comes from the median of the year kept. A margin between the usual medians and the one of 2021 is « mauvais »,
    with this reserve;
  - restaurants and bars have a gross margin that looks right in the source (53.68 and 57.25 %), but they transform what they buy: not compared;
  - the class says what most of its companies do. Echo does not know whether this one also sells services;
  - without a balance sheet read by the code, a Benchmark that records nothing outside the resale of goods is not asked again: the code does not
    know whether it had a net margin to compare. « Limites » still name it among the agents without a finding;
  - not tried with a real model. An analysis saved before this change keeps its sentences.
- **Alternatives rejected**: the line of the comparison (the screen wrote it in very large letters until UX-14, it became 15 lines high); a sentence of its
  own before the reserve (the agents that no longer read the reserve would have read it); « Limites » alone (far from the figure that it
  corrects); comparing with the years before 2021 (older still, and every figure of the comparison would change just before the defense); a new
  code for the limit (see above).
- **Tests (written first)**: `test_sector_cautions.py`, on the rows of the source recorded for the classes 4639 and 4669 and on invented ones.
