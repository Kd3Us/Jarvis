# Yearly cost and price per type of user (PRD-02)

What one year of Echo costs for each type of user, intensive use included, and why the price follows the value and not
the cost of the AI. The calculation is in a workbook,
[echo_annual_cost_model.xlsx](cost_model/echo_annual_cost_model.xlsx): every input of the calculation is on its sheet
« Assumptions », with its source and its status, and the results follow when an input changes.

**What is known**

- The prices are public, without tax, read on 2026-12-28.
- The cost of an analysis was measured ([D18, D36](DECISIONS.md)), on two-page demo documents: the code accepts 20 pages.
  With Qwen4-Max, the first model of Echo, it was measured before the last large change of the analysis (D36), and not again.
- **On 2026-12-28 our account gets error 403 with Qwen4-Max.** If it stays so, DeepSeek V4.1 Flash becomes the default model (decided
  that day by the project lead, ticket QUA-07), and its lines are then the ones to read below.
- The text sent for a chat question was computed from the requests that the code builds, for two scenarios that we chose: a
  usual question (two calls to the model, one read of the document) and a heavy one (three calls, two reads).

**What is not known, to validate**

- The amounts of use, the hours of support, the number of customers (50), the length of a usual answer and the proposed
  prices are assumptions. Nobody has used Echo for a year, and no customer was asked.
- The hosting is counted here and does not exist today. The voice is counted for dictated questions: a live conversation (VOI-06) sends a
  long question several times, for about €0.005 more ([D67](decisions/D67-voice-conversation.md)). Customer accounts do not
  exist either, and the work to build them is not counted ([PERSONA.md](PERSONA.md)).

## The answer

- **For the director in usual use, the AI is the smallest cost**: about €8 a year with Qwen4-Max, €2 with DeepSeek V4.1 Flash,
  less than 2 % of the proposed price. Two hours of human help cost at least ten times more. This is not true for everyone: for the
  salesperson, with 30 analyses a month, the AI is the largest cost with Qwen4-Max, €97 of €196.
- **In intensive use, Qwen4-Max can cost more than the price.** A director who runs two analyses and asks 50 heavy questions
  by voice every working day costs €851 a year with it, against a price of €468. With DeepSeek V4.1 Flash,
  €300. The [benchmark](../model_benchmark/README.md) is there to choose the model (ticket QUA-07).
- **So the chat needs a limit.** With Qwen4-Max, the director's price covers his two analyses and at most 20 heavy
  questions per working day; with DeepSeek V4.1 Flash, 96. Nothing is left then, so the limit must be lower. And a heavy question is not the dearest one:
  today the code does not limit how much one answer reads in the document.
- **The price cannot come from the cost.** The cost is the floor. The price comes from what the user gains.

| Per customer and per year | Director | Finance director * | Consulting firm * | Salesperson * |
|---|---|---|---|---|
| Usual use: analyses / chat questions per month | 2 / 20 | 12 / 180 | 60 / 600 | 30 / 150 |
| AI with Qwen4-Max: analyses / chat / voice | €4 / €4 / €0 | €25 / €36 / €1 | €126 / €119 / €2 | €63 / €30 / €4 |
| AI with DeepSeek V4.1 Flash: the same three | €1 / €1 / €0 | €5 / €8 / €1 | €27 / €25 / €2 | €13 / €6 / €4 |
| Infrastructure, shared by 50 customers | €10 | €10 | €10 | €10 |
| Human support | €89 | €179 | €358 | €89 |
| **Total cost, usual use**, with Qwen4-Max | **€108** | **€250** | **€614** | **€196** |
| Same, with DeepSeek V4.1 Flash | €101 | €202 | €421 | €123 |
| Intensive use: analyses / chat questions per month | 44 / 1,100 | 110 / 1,100 | 440 / 3,300 | 220 / 1,100 |
| **Total cost, intensive use**, with Qwen4-Max | **€851** | **€1,079** | **€3,270** | **€1,221** |
| Same, with DeepSeek V4.1 Flash | €300 | €418 | €1,106 | €378 |
| **Proposed price** (per month) | **€468** (€39) | **€1,188** (€99) | **€2,988** (€249) | **€708** (€59) |

What one use costs, with Qwen4-Max then with DeepSeek V4.1 Flash: an analysis €0.16 or €0.034, a usual question €0.017 or
€0.004, a heavy question €0.048 or €0.011, the voice of a question €0.002 with both. The workbook calculates with Qwen4-Max:
for the other one, write 2 on the first line of « Assumptions ». The external services that Echo reads, sector figures and company directory, are free.

\* Later paths: Echo has nothing made for them today ([PERSONA.md](PERSONA.md)). The analysis of a salesperson is counted
as the one of a balance sheet, which he would not have.

## Why €39 a month for the director

1. **What it must bring back.**
   - Time: at €44.70 an hour, the average cost of an hour of work in France
     ([INSEE, 2025](https://www.insee.fr/fr/statistiques/9036065)), the price is repaid by ten and a half hours saved in a
     year: 26 minutes per analysis with 24 analyses a year, 2 h 37 with four. The time really saved was never measured.
   - One decision: the demo company (€7.2 million of sales, fictitious) lives on an overdraft. If its customers pay one day
     earlier, it has €19,726 more in cash and saves about €801 of interest a year, at 4.06 %, the average cost of new bank
     loans of €1 million or less
     ([Banque de France, October 2026, provisional](https://www.banque-france.fr/fr/statistiques/credit/financement-des-entreprises-2026-10)).
     A bit more than half a day repays the year. Echo shows what the customers still owe, in days of sales; it computes no
     interest and does not collect the money.
2. **What he would pay elsewhere**, per month: €20 for a dashboard made from his accounts and €160 with a monthly
   meeting ([one accounting firm in Paris](https://audit-experts.fr/tarifs/)); €69 to €104 for cash-flow software paid by
   the year, up to €5 million of sales, on quote above ([Okimia, formerly Fygr](https://www.fygr.io/fr/tarifs)); €79 for
   the highest plan of accounting software ([Pennylane](https://www.pennylane.com/fr/tarifs/)).
3. **Hence the place of Echo**: above the dashboard, because it explains, compares with the sector and answers questions;
   well below the meeting with the accountant, which it prepares and does not replace.

For the three others the price follows the number of files: €8.25, €4.15 and €1.97 per analysis, against €19.50 for the
director. So 11, 6 and 3 minutes must be saved on each one.

## Not counted

The salaries of the people who build and sell Echo, payment fees, taxes, insurance, legal and data protection advice. A
provider that keeps no data, or a model hosted in Europe, would probably cost more: no price was asked.

## To validate

- **The use**: ask five directors how many documents they would analyse in a year, and what they would ask.
- **The time saved**: time three people who compute the 12 indicators by hand, then with Echo.
- **The cost of the AI**: after the paid run of QUA-07, replace the cost of an analysis and the size of a question in the
  workbook. For a question, the log of the API gives both numbers, on its lines `llm_call ... role=chat`: the sum of
  `prompt_tokens` is the text sent, the sum of `completion_tokens` is the text written. Keep them apart: their prices differ.
- **The price**, with real customers, before it is shown as more than a proposal.
