# How the prompts changed, and what did not work (PRD-07)

The course subject asks the decision log for three things: the models chosen ([D18](DECISIONS.md),
[D64](decisions/D64-default-model.md)), the evolution of the prompts and what did not work. The decisions hold the details of the
last two. This page puts them in order, with nothing new. The dates are those of the commits.

**The lesson, the same in both lists: a prompt asks, only the code guarantees.** The value of a computed figure, its source and the
approval are in the code. What still rests on a prompt alone is listed in [ARCHITECTURE.md](ARCHITECTURE.md), 5.2.

The prompts did not all become shorter. The one of the orchestrator was cut from 2,103 to 1,221 characters because of a quota, and a
test keeps it under 1,300. The one of Bilan grew from 3,013 to 4,983 as rules were added.

## The prompts

They are in [backend/prompts/](../backend/prompts) and in the files of the [agents](../backend/agents/specialists). `git log --follow` on
one of them gives each version.

| Date | Prompt | What was wrong | What changed in it | What the code guarantees since |
|---|---|---|---|---|
| 30 November | Orchestrator | Too many tokens for the free plan of Groq; 85 % of them were what we sent | Shorter, without its example | An agent stops as soon as its findings are recorded (D9) |
| 1 December | Bilan | It could compare two numbers in its head or forget a ratio, and our own table gave four thresholds without a source | One finding for each computed ratio, « hausse » or « baisse » from the sign of the gap, one threshold, with its source | Nothing at first. Later the figure, and the main indicators when it leaves them out (D22, D36). Then the side, and the direction when the words next to the figure say the opposite: before, « bon » was accepted for a gross margin that falls (DAT-14, [D72](decisions/D72-side-from-the-code.md)) |
| 1 December | Synthèse | Without any real finding, it could invent | « N'enregistre aucun constat », added to its task in that case | Without a real finding, it has no tool to record one (D6) |
| 2 December | All | English words in French sentences; a gap between two percentages written in % | « Tout en français », gaps in points | « despite » came back all the same: the code replaces three words, « despite », « however » and « whereas » (D19) |
| 2 December | Interne, Benchmark | Interne spent its six turns guessing the names of columns and recorded nothing; Benchmark left out the sales | Interne reads the whole tables | The last turn can only record; no comparison without the sales (D19) |
| 3 December | Orchestrator | It wrote « Limites » itself, and could say more or less than the truth | « N'écris aucune section Limites » | The code writes them from what really happened (D20) |
| 25 December | Bilan | It left the overdrafts out of the short-term debts | Two prompts. When the code has read the balance sheet, the agent names an indicator and writes no formula; otherwise it keeps its formulas, corrected | When the code has read the balance sheet: the value, the formula, the amounts and the source (D22) |
| 26 December | Bilan | « Délai clients » read as the time the customers take to pay | « Ne les présente jamais comme un délai » | The effect on cash is computed by the code (D25) |
| 27 December | Benchmark | It compared delays that are not counted the same way, and copied the figures itself | It comments lines that are already computed | Two margins only; the gap, the year and the reserve are written by the code (D33) |
| 27 December | Bilan | Sentences for an accountant, not for a director | « Cette année », « l'année précédente », « baisse de X points » | The names of the ratios, the glossary and the limits are ours, in everyday words (D35) |
| 27 December | Bilan, Synthèse | The gross margin in no finding, one ratio both good and bad, the actions written twice | Every indicator is kept; only Synthèse writes actions | In an analysis of the API: the six main indicators when they can be judged, one side for each, no action from another agent (D36) |
| 29 December | Chat, for a spoken question | An answer made to be read is too long to be listened to | A few sentences, two figures at most | Nothing: to be adjusted by listening ([D42](decisions/D42-spoken-answers.md)) |

## What did not work

| What we tried | What happened | What we did |
|---|---|---|
| The free plan of Groq, 8,000 tokens a minute | 226 seconds and 14 refused calls for one analysis; still about 190 seconds and 7 to 9 refusals with fewer tokens | Together by default, about two minutes (D9, D18) |
| Counting the tokens from the characters | The real count was about 30 % higher: a request was refused all the same | The real count of the call before (D15) |
| A model that computes, or copies its figures | On 1 December the findings had neither figure nor formula. Later, an amount was attributed to the wrong line of the balance sheet | The code computes, and looks for a source for each number of a sentence (D12, D22, D24) |
| An invented reference for the sector | A comparison with figures that nobody had measured | The public ratios of the INPI, a dated copy of them for two classes, or no comparison (D17, D32) |
| Comparing the payment delays with the sector | The INPI counts 360 days and includes the VAT in the sales, we do not | Two margins are compared, nothing else (D33) |
| Qwen4-Max as the main model | Our account is refused (error 403), probably because this model needs a setting that lets the provider keep the prompts | DeepSeek V4.1 Flash, and the setting stays off ([D64](decisions/D64-default-model.md)) |
| 2,048 tokens for the last answer of an agent | 2 real analyses out of 6 were partial: the answer was cut | 4,096 tokens: 5 out of 5 were complete ([D65](decisions/D65-last-answer-limit.md)) |
| Reading the layout of another balance sheet | 51, 6 and 0 values out of 79 | New rules to read the tables: 69, 78 and 79. This is the code alone, measured without a model ([D57](decisions/D57-balance-sheet-layouts.md)) |
| Trusting the model when an amount is printed on two lines | It gave one line only, 4 times out of 4: a margin of 19.44 % instead of 20 % | The code sees the two lines and gives no margin ([D57](decisions/D57-balance-sheet-layouts.md)) |
| Reading a scan or a photo | A clean scan can be read, a photo gives 19 indicators out of 45, and our checks let wrong digits through | Refused with a message. On the roadmap ([D58](decisions/D58-scanned-documents.md)) |
| Asking for an approval each time an agent wants the export | A test model that obeys a trap asked four times, with titles written by the attacker | One request for an analysis, and always a click ([D45](decisions/D45-injection-tests.md)) |
| A folder of documents, notes with links | Two studies: days of work, and at this size no gain seen on the notes | Not before the defense ([D59](decisions/D59-session-folder.md), [D60](decisions/D60-linked-notes.md)) |

## What is not known

- No decision measures the effect of a change of prompt alone. The closest is D9, and the code changed at the same time. The
  [benchmark](../model_benchmark/README.md) can give such a measure, once paid runs are made.
- A model answers differently from one run to the next. « It happened » is not « it always happens »: the counts above say how many times
  we looked.
