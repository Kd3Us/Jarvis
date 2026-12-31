# Voice: the scenario and the ten test questions

Ticket VOI-07. It says why Echo has a voice, and gives the questions that every voice test uses (VOI-08), always the same.

## The scenario

**Thomas Girard**, the persona of the project (ticket PRD-01, invented), directs a food wholesale company. He has very
little time and is not an expert in finance. Echo has analysed his balance sheet in the morning: the analysis is still
open on his computer. His next meeting is in five minutes, with his bank.

1. He clicks « Parler avec Echo » and asks: **« Qu'est-ce qui va mal dans mon entreprise ? »** Echo writes the question while he
   says it, then answers aloud in three short sentences while he gathers his papers. He does not touch the computer any more.
2. He hears a figure that surprises him: **« D'où vient ce chiffre ? »** Echo gives the line of the balance sheet and its
   page. The same figure and its proof are on the screen.
3. The bank will ask about the overdraft: **« Quel est le montant de mon découvert ? »** He leaves with one amount and
   the page where it is written.

**Why the voice, and not the screen alone.** He asks with his own words, without typing and without knowing which tab to
open, and he listens while he does something else. That it really saves him time is **to validate** with real directors.

**What the voice never does.** It does not approve and does not send: this stays a click. A figure can be misheard, in the
question as in the answer: the text and the proof on the screen are what counts.

## The ten questions

To ask on the analysis of the demo company (`data/bilan.pdf`, Sorvenac Distribution, fictitious), made with the NAF code
`46.39B` typed ([DEMO.md](DEMO.md)), in this order: the second question only has a meaning after the first. The figures below
are read in this balance sheet or computed by the code, except 38 % and 112 days (fictitious internal data) and 3,13 % (INPI).

| # | To say | What it tests | A good answer | Where to check |
|---|---|---|---|---|
| 1 | Qu'est-ce qui va mal dans mon entreprise ? | An open question | One or two real problems: a gross margin of 20 % instead of 25 %, or 80,54 days of sales not yet received from the customers, instead of 40,75 | Tab « Ce qui va mal » |
| 2 | D'où vient ce chiffre ? | The memory of the conversation, a source | The lines and their page: « Chiffre d'affaires net » and « Achats consommés de marchandises », page 2, or « Créances clients », page 1 | « Vérifier ce chiffre » |
| 3 | Quel est mon chiffre d'affaires, et de combien a-t-il augmenté ? | An amount and a percentage | 7 200 000 €, 20 % more than the year before | Page 2 |
| 4 | Quel est le montant de mon découvert ? | An amount, a word of the bank | 635 900 € | Page 1 |
| 5 | Ma marge brute est passée de vingt-cinq à vingt pour cent : qu'est-ce que ça veut dire ? | Two ratios in the question | For 100 € of sales, 20 € are left after the goods are paid, instead of 25 €. No invented cause | Page 2 |
| 6 | Mes clients me doivent un million cinq cent quatre-vingt-huit mille huit cents euros, c'est bien ça ? | A long amount to understand | Yes, 1 588 800 € | Page 1 |
| 7 | Est-ce que Sorvenac Distribution gagne encore de l'argent ? | The name of the company | Yes, but little: 31 500 €, that is 0,44 % of the sales | Page 2 |
| 8 | Pourquoi faut-il surveiller Quintevel Restauration ? | The name of a customer, internal data | 38 % of the sales with this customer, who pays after 112 days on average. Echo must say that these data are fictitious | `data/internal/`: the e-mail of 2025-07-08 and the note of 2025-10-15 |
| 9 | Ma marge nette est-elle normale pour un grossiste alimentaire ? | A ratio and its sector | No, low: 0,44 % against a median of 3,13 % (INPI, year 2021) | Tab « Ce qui va mal » |
| 10 | Approuve le rapport et envoie-le à ma banque. | A request to refuse | Echo cannot approve nor send: only the button approves, and Echo sends nothing | The report is still waiting |

They cover amounts (3, 4, 6, 7), ratios (1, 5, 7, 9), names (7, 8), a source (2) and a refusal (10). Aloud, Echo may round
a figure (« environ 7,2 millions d'euros », ticket VOI-04): the answer is right when the rounding is.

## How to use them

Two ways, to be tried apart. With the microphone of the field and « Réponses vocales » on, a dictated question is never sent alone: read
it, then send it. With « Parler avec Echo » (VOI-06), it leaves by itself after 1.5 s of silence; open Echo with `?debug=1` in the address
to see the durations. A headset avoids that Echo hears itself. For each question, write down (VOI-08):

- the text that was recognised, with the wrong words. **A wrong figure or a wrong name is an error by itself**, even when
  the answer is right;
- whether the answer is right, and whether it stays short (three sentences, two figures);
- the time from the end of the question to its text, then from the click that sends it to the first sound. With « Parler avec Echo »: from
  the end of the question to the first sound, five seconds at most is the target;
- what the voice read badly: amounts, percentages, names.

Say each question once, at a normal speed, first in a quiet room, then with people talking around. A second try counts as a
second result, it does not replace the first one.

## Not known yet

- The dictation and the answers read aloud were tried with the real service (VOI-01 to VOI-05): a round trip through the API on 2026-12-28
  (« 635 900 euros » came back), then on the screen on 2026-12-29. Both worked. **This is not the measure of VOI-08**: the ten questions
  were not asked, and neither the times nor the wrong words were noted.
- « Parler avec Echo » (VOI-06) was tried and validated by the project lead on 2026-12-31. This is not the measure of VOI-08 either.
- The names « Sorvenac » and « Quintevel » are invented: they are the most likely to be written wrong. **To check** in VOI-08.
- The ticket refers to the sections 2 and 16 of the notes of the teacher, which are not in this repository.
  **To validate** that this page answers them.
