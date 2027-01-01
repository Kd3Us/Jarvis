# Questions about Echo, and our answers (PRD-03)

One honest answer for each question of the first defense, short enough to be said aloud. The questions are those of
section 20 of the notes taken that day: 35 of them, Q1 to Q35 in the order of that list.

**State on 2026-12-29.** « Done »: on `develop`. « In review »: written and tested, its pull request is open. « Not
done »: nothing exists, and we say so. Read every « In review » line again before the defense: if its ticket is not merged
by then, the answer becomes « not done yet ».

**For all the answers.** The real analyses since 27 December used the model DeepSeek V4.1 Flash, on our own fictitious balance
sheets only ([checklist](CHECKLIST_INT-01.md), [D65](decisions/D65-last-answer-limit.md)). It has been the default of the program since
28 December: our account gets error 403 with the one before it, Qwen4-Max ([D64](decisions/D64-default-model.md)). The time and the
cost measured with Qwen4-Max are older than the last large change ([D18](DECISIONS.md)). What we changed in the prompts and what
did not work: [PROMPTS_AND_FAILURES.md](PROMPTS_AND_FAILURES.md).

**Who answers.** The questions are in four parts. Jules, the project lead, takes all of them (decided on 2026-12-28).

| Part | Questions | Who |
|---|---|---|
| A. Product, price and value | Q4, Q5, Q6, Q8, Q28, Q34, Q35 | Jules |
| B. Models and agents | Q1, Q2, Q3, Q7, Q9, Q10, Q16, Q17 | Jules |
| C. Figures and data | Q11 to Q15, Q18 to Q23 | Jules |
| D. Screen, storage and operation | Q24 to Q27, Q29 to Q33 | Jules |

## A. Product, price and value

**Q4. Do the announced costs include the chat and an intensive use? What would a year really cost?**

No. The €0.15 we announced is one analysis with Qwen4-Max, without the chat. By our calculation, with the model we use now, a
director who runs two analyses and asks twenty questions a month costs €101 a year: €2 of AI, the rest is hosting and two hours of
help. With two analyses and fifty heavy questions by voice every working day, €300. With Qwen4-Max it would be €108 and €851. The
chat needs a limit. These uses are assumptions.

*Done: [COST_MODEL.md](COST_MODEL.md) and its workbook.*

**Q5. Who is the main user, and what does the product bring?**

The director of a small company who is not a finance expert. He drops his balance sheet and reads, one to two minutes
later, what is wrong, what works and what to do, in everyday French, with the origin of each computed figure. This
director is invented: we interviewed nobody.

*Done: [PERSONA.md](PERSONA.md).*

**Q6. What is the strong point, the weak point, what is still unclear?**

Strong: each computed indicator shows its formula, the amounts used and the page of the PDF. Weak: we only tried Echo
on our own fictitious balance sheets, and the sector figures of the demo are those of 2021. Unclear: the price, who
answers for a decision taken after a wrong sentence, and whether a bank would accept the report.

*Done: [PERSONA.md](PERSONA.md), « Strengths, weaknesses, grey zones ».*

**Q8. Which concrete use justifies the voice?**

A director whose next meeting is in five minutes, with his analysis open on his computer. He asks « Quel est le montant de
mon découvert ? » and listens while he gathers his papers. We wrote ten such questions with the expected answers. The
dictation and the answers read aloud were tried with the real service and work; their errors and their delays are not measured
yet. He can dictate his question and read it before he sends it, or talk with Echo without touching the computer, and speak
over it: we tried this live conversation on 31 December. The salesperson, your example, comes later: Echo would have to work
without the customer's balance sheet.

*Scenario done: [VOICE_SCENARIO.md](VOICE_SCENARIO.md). Dictation and reading aloud done: VOI-01 to VOI-05, tried on 28 and 29
December 2026. Live conversation: VOI-06 ([D67](decisions/D67-voice-conversation.md)). Measure of the errors: not done, VOI-08.*

**Q28. What is the real difference with a well-built Excel file?**

For someone who masters Excel: the PDF is read for him, his margins are compared with public sector figures, every
computed figure shows its formula and its page, and Echo proposes what to do. Our director does not have to know which
ratios matter. Excel is more flexible, and with Excel the data stays on the computer. Echo does not yet join several
sources, and its sector figures are old.

*Done: [PERSONA.md](PERSONA.md), « What is different ». Simulation done: [D54](decisions/D54-simulation.md).*

**Q34. How does the tool move jobs towards more valuable work?**

It takes over four tasks: copying the lines, computing the ratios, looking for the sector figures, writing a first
summary. Our director does none of them, he waits for his accountant: for him Echo replaces a wait. The time saved is that
of whoever prepares the figures, who can then call the customers or list the discounts to review. Echo proposes actions,
people decide. We measured no time saved, so we announce none.

*Done: [VALUE_AND_IMPACT.md](VALUE_AND_IMPACT.md), a short page.*

**Q35. Which economic and social value does the product want to create?**

Economic: a decision taken as soon as the balance sheet is there, on figures that anyone can check. Social: a director who
is not an expert gets a first reading in everyday French, and comes prepared to his accountant. Both are what we aim at,
not results we measured.

*Done: [VALUE_AND_IMPACT.md](VALUE_AND_IMPACT.md).*

## B. Models and agents

**Q1. How does the benchmark of the models measure quality, speed, cost and « agentic performance »?**

The tool is ready, but we have no result yet: the paid run is still to be made. Each model gets the same five tasks with
the real code of Echo: extraction, financial reasoning, synthesis, document search, conversation. Quality is the average of
the five scores. The agentic performance is the share of whole analyses that succeed. Time, speed and cost are measured
apart.

*Tool done, result not done: [model_benchmark](../model_benchmark/README.md).*

**Q2. Why these models and these providers? Which one is the best compromise?**

By trial, before any comparable measure: it is a fair criticism. We left the free plan of Groq because of its quotas: an
analysis took three minutes and could be refused. With Together it takes one to two minutes. We cannot name the best model
yet, but the rule is written: 60 points at least on each task, five points at most under the best one, then the cheapest.

*Choice of the provider done: [D18](DECISIONS.md). Choice of the model by the measure not done:
[D50](decisions/D50-model-benchmark.md). Until then: DeepSeek V4.1 Flash, four times cheaper than Qwen4-Max, which our account
cannot use ([D64](decisions/D64-default-model.md)).*

**Q3. What is an SDK, compared with an API? Can the provider be changed easily?**

The API is the service itself, called over the network. An SDK is a library that makes these calls for us. Echo calls
the API of Together directly and uses the SDK of Groq. Changing provider is two settings, its name and its key: in our
tests the same analysis passes with both, with simulated answers. Formats, errors and quotas differ, and we listed the
differences.

*Done: [PROVIDERS.md](PROVIDERS.md). Limits: Groq was not called for real since the last changes, and the voice only works with
Together.*

**Q7. Why a model for images, if the conversation model can already read them?**

With DeepSeek V4.1 Flash, one model does both. We keep the calls apart, on purpose: the one that reads the photo does not know
the analysis, and the chat never sees its answer. A model can misread a digit, so no figure of the balance sheet comes from an
image. We have no recorded result with a real photo yet.

*Done: [D62](decisions/D62-image-questions.md). With another model for the chat, the images would go to a second one.*

**Q9. Why ChromaDB and a search in documents? How would it connect to the knowledge of a company?**

ChromaDB keeps our texts in memory and finds them by meaning. The tables say that a discount rose, the e-mails say why.
With twenty e-mails and a few notes it is not indispensable: it shows the way. The next step is a folder: the user drops
his own documents, and Echo searches them for his session only. We studied it: two to three days of work, after the
defense.

*Search done, on fictitious documents. Folder not done: [D59](decisions/D59-session-folder.md), tickets DOS-02 and DOS-03.*

**Q10. What happens between the PDF and the report?**

The code reads the tables of the PDF, in memory; a model only says which line is which, without seeing the amounts. The
code checks the totals and computes the indicators. Then an orchestrator calls four agents: balance sheet, internal data
(invented, so for the demo only), sector, synthesis. For that, the text of the document goes to the provider of the model. The director reads the result,
approves it, and only then does the report exist.

*Done: [ARCHITECTURE.md](ARCHITECTURE.md), sections 2 and 3.*

**Q16. How are the agents chosen, ordered and run? What happens when one fails?**

A model, the orchestrator, chooses them: the four agents are its tools, and no order is written in the code. Its
instructions ask for the sector after the balance sheet, and the synthesis last. They run one after the other. One that
did not finish is started again once; if it still fails, the analysis goes on, marked « Analyse partielle ». If the
provider never answers, it stops with a message.

*Done: [ARCHITECTURE.md](ARCHITECTURE.md), section 4, and [D30](DECISIONS.md).*

**Q17. How are the results guaranteed without depending only on the model?**

What must be exact is done by the code: the amounts, the formulas, the checks, the comparison with the sector, the limits
and the approval. The model writes the sentences, and a number that matches nothing we read is marked « sans source ». If
the tables of a PDF cannot be read, the model gives the figures, and « Limites » say so. The summary and the chat are not
guaranteed.

*Done: [ARCHITECTURE.md](ARCHITECTURE.md), sections 5.1 and 5.2.*

## C. Figures and data

**Q11. How are several formats of balance sheet handled and normalised?**

Every balance sheet becomes the same list of fields, checked by the code before any calculation. A missing or doubtful
amount is said, never guessed. We drew the same accounts in three other layouts: the code reads 69, 78 and 79 values out of 79,
none wrong. This is the code alone. With the real model, one of them gave a wrong margin in our trial: the code now sees the
case and gives none. The tax return forms are not read. A scan is refused, even with a text in it.

*Normalisation done: [balance_sheet.md](schemas/balance_sheet.md). Layouts done: [EXTRACTION_MATRIX.md](EXTRACTION_MATRIX.md). Refusal
of the scans done: [D58](decisions/D58-scanned-documents.md); a scanned page without any text, among normal pages, is still ignored. Tax
return forms (« liasse fiscale ») not done, no ticket. Reading the scans is on the roadmap.*

**Q12. How can data from banks and from different software be compared?**

Not done: Echo only reads a balance sheet in PDF. The common list of fields is what makes it possible later: each new
source needs its own reader, which fills the same fields and passes the same checks. The first one to add is the trial
balance (« balance des comptes ») that you suggested.

*Not done, no ticket: the trial balance is on the roadmap.*

**Q13. Where does the NAF code come from? Why not use the official SIREN or SIRET number?**

The user types the NAF code, or his SIREN or SIRET, and Echo reads it in the official directory. In January 2027 this
directory moves to the NAF 2025, while the sector figures keep the old codes: Echo converts with the official table of the
Insee, and the user picks his activity when there are several. Without a code, an agent proposes one, marked as not
official. For the fictitious demo company we type `46.39B`.

*Done: [D31](DECISIONS.md). Conversion done: [D63](decisions/D63-naf-2025.md), not tried with a real SIREN of January.*

**Q14. Does the comparison include possible customers and partners, or only competitors?**

None of them by name. Echo compares two margins with a group: the companies of the same activity and size, 162 of them
for the demo. It also names up to five close activities, with a reason for each. Possible customers and partners need other data:
they are a later step of the same comparison.

*Group done: [D33](DECISIONS.md). Close activities done: [D56](decisions/D56-close-activities.md). Customers and partners are not in the
product: study in ticket BEN-05.*

**Q15. Are the data recent enough?**

No, and Echo says it. For the demo the sector figures are those of 2021, the last complete year of the public source.
The year and the day of reading are written beside each comparison, with a warning when the data are more than two years
old.

*Done: [D32](DECISIONS.md). A more recent source: not chosen, no ticket.*

**Q18. Does the temperature produce scenarios? How would a reliable simulation be built?**

No. The temperature changes the words, not the accounts, and ours is fixed. A reliable simulation is a calculation: the
user moves a price or a cost, and the code computes the margins again with the same formulas, without any model.

*Simulation done: [D54](decisions/D54-simulation.md). Scenarios from the news or the market: not done, no ticket.*

**Q19. What is the exact formula of the indicators, and how can the user check it?**

Twelve formulas are in one tested module. « Vérifier ce chiffre » shows the formula, the amounts and their page. For
example the operating margin is the operating income divided by the sales: 65,000 ÷ 7,200,000 = 0.9 %, against 4.3 %
the year before.

*Done: [registry.py](../backend/indicators/registry.py), [D27](DECISIONS.md).*

**Q20. Where does each figure come from, and how is it found in the PDF?**

Each computed figure lists its amounts, with their label and their page. A sector figure gives its public source and its
year. A number that matches nothing we read is marked « sans source ». One click opens the PDF at that page, with the line
highlighted, as long as Echo still has the PDF.

*Done: [D22, D24, D27](DECISIONS.md), [D55](decisions/D55-cited-page.md).*

**Q21. How are the customers who pay late identified? Do you have the invoices?**

No. A balance sheet gives one total, so it cannot say who pays late. The invoices are needed: customer, amount, dates
of issue, of maturity and of payment. The delays per customer shown in the demo are fictitious internal data, marked
as such.

*Not done, no ticket: reading invoices is on the roadmap ([D25](DECISIONS.md)).*

**Q22. Is the DSO weighted by the amount of the invoices? What does it measure?**

Not by invoice: we have no invoices. It is one total over another: receivables ÷ sales × 365. A large unpaid amount weighs
more, but nothing says who owes it. It says how many days of sales are waiting to be paid, all customers together. You were
right, so we renamed it « Créances clients en jours de chiffre d'affaires (agrégé) ».

*Done: [D25](DECISIONS.md).*

**Q23. How do you explain the effect on cash of 45 days instead of 79?**

One day of sales is the yearly sales divided by 365: €19,726 for the demo company. From 79 days to 45, 34 days come back:
about €670,000, once, at constant sales. It is money received earlier, not more profit, and an order of magnitude, because
receivables include VAT and sales do not. On the screen, the demo shows its own case: 80.5 days against 40.7 the year
before, €785,040 tied up at constant sales.

*Done for the case on the screen, computed by the code (« trésorerie immobilisée », [D25](DECISIONS.md)). The one of 79 and
45 days is our calculation by hand.*

## D. Screen, storage and operation

**Q24. Does the chat rely on the document search, on the normalised data or on the final report?**

On the finished analysis: its findings and its summary are given to the model as data, not the normalised balance sheet.
When that is not enough, it can read the text of the PDF again, make a calculation or, for the demo only, search the internal
notes. Only this last one is a document search (RAG). It can change nothing and approve nothing.

*Done: [D14](DECISIONS.md), [D66](decisions/D66-demo-data.md).*

**Q25. Why one long page instead of tabs?**

You were right, it changed. There are five tabs: « Ce qui va mal », « Ce qui va bien », « Quoi faire », « Tableau de bord »
and « Rapport final ». The essential comes first, the formula and the source open with a click.

*Done: [D26, D27](DECISIONS.md), [D48](decisions/D48-dashboard.md).*

**Q26. Why no dashboard and no financial charts?**

There is one now: six key figures at most, then up to four charts, drawn only from figures given by the code.

*Done: [D48](decisions/D48-dashboard.md).*

**Q27. Why no simulation with sliders?**

There is one now. Four sliders: selling price, quantities, purchase cost, other costs, up to 30 %. The real and the simulated
values are side by side. It stops at the operating income: the tax is not simulated.

*Done: [D54](decisions/D54-simulation.md).*

**Q29. Where are the results stored, and when do they meet the human approval?**

In the memory of the program, on the user's computer: nothing is written to disk. The result is shown first. The report
does not exist before the click on « Approuver et générer », and the server refuses to give it before. One exception, on
purpose: the user can save his own copy of the analysis in a file before he approves. No agent can.

*Done: [HUMAN_VALIDATION_AUDIT.md](HUMAN_VALIDATION_AUDIT.md).*

**Q30. How is an analysis exported and loaded again? What if the user exports nothing before the end?**

He saves it in a file, with its balance sheet and the conversation, except questions about images, and loads it later; the
approval is asked again. One hour before the deletion, the screen warns him and offers this file. If he saves nothing, the
analysis is lost after 24 hours, or when he starts another one or stops the program, without a question then. A new one
costs €0.03 or €0.16, depending on the model.

*Done: project file ([echo_project.md](schemas/echo_project.md), UX-05), deletion after 24 hours (QUA-05), button and warning
before the deletion (UX-06). Not done: a question before another analysis replaces this one.*

**Q31. How do you reconcile confidentiality, zero data retention, temporary storage and the cost of a new analysis?**

With three places. On our side, the memory of the program only, deleted after 24 hours. At the provider,
Together gets the text, and « Prompt storage » stays off on our account: by its documentation, it then stores neither prompts
nor answers. We would rather change the model than turn it on. At the user's, his own file: no second analysis to pay. We
still only send fictitious data.

*Done: memory only ([D7](DECISIONS.md)), 24 hours and notice on the screen (QUA-05). Setting of the account: decided
on 2026-12-28, to check on its page before the defense.*

**Q32. What is the Streamlit screen for?**

It is the backup of the demo. If the React screen fails, the same agents run behind a simpler screen. It cannot discuss the
analysis and does not use the reading of the balance sheet by the code, so it is not a second product.

*Done: [D11](DECISIONS.md), [DEMO.md](DEMO.md).*

**Q33. How would the infrastructure grow with the number of users?**

Today: one computer, one analysis at a time, everything in memory. At 130 seconds, the longest we measured with Together,
that is 27 analyses an hour. The next steps would be one session per user and a queue, then several workers and a shared
store that forgets. Kubernetes only if a measure asks for it.

*Not done, on purpose.*

## Not done yet, in one place

**The roadmap** of the backlog (ticket PRD-05): account balances, invoice-level data, scaling, scanned documents, ontology.
Its order is to be confirmed.

| Subject | Where we are | Follow-up |
|---|---|---|
| Result of the model benchmark (Q1, Q2) | The tool and the rule exist, the measure does not | A first try for $0.60 at most, then the paid run of QUA-07: three measures per model |
| Groq on the current version (Q3) | Not called for real since the last changes | One real analysis before the defense |
| Real balance sheet, real director (Q5, Q6, Q34, Q35) | None yet; no time saved is announced | To plan |
| Voice (Q8) | Dictation and answers read aloud tried with the real service on 28 and 29 December; the live conversation (VOI-06) is in review | Its errors and its delays are not measured: VOI-08 |
| Images (Q7) | The question and its answer are in place; no result with a real photo is recorded | Make the three checks of [CONFORMITY_REVIEW.md](CONFORMITY_REVIEW.md), G4, and write them down |
| Folder of documents of the user (Q9) | Studied, two to three days | DOS-02 and DOS-03, after the defense |
| Tax return forms (Q11) | Not read | No ticket |
| Scanned balance sheets (Q11) | Refused at the upload, with or without a text in them | Roadmap, studied in [D58](decisions/D58-scanned-documents.md) |
| Trial balance, bank exports (Q12) | One reader per source, same fields, same checks | No ticket: the trial balance is on the roadmap (« account balances ») |
| Invoices (Q21) | Not read; they need their own fields | No ticket: roadmap |
| SIREN from January 2027 (Q13) | Conversion done, tested with a directory of our own that answers as in January | A real SIREN on 6 or 7 January |
| Customers and partners to look for (Q14) | A later step of the comparison, with other data | Study in BEN-05 |
| Sector figures after 2021 (Q15) | The year and a warning are written | No ticket |
| Scenarios from the news or the market (Q18) | The simulation changes prices, quantities and costs only | No ticket |
| A question before another analysis replaces this one (Q30) | Nothing is asked: only the deletion after 24 hours is announced | No ticket |
| No data kept by the provider (Q31) | « Prompt storage » stays off: to check on the page of the account | QUA-05 |
| Several users at once (Q33) | One analysis at a time | After a measure of the real need |
