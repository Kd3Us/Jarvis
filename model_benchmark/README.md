# Model benchmark (QUA-07)

Which model should run Echo? Three candidates get the same tasks, on the same data, and are measured by the same
rules: quality, analyses that succeed, latency, throughput, cost of an analysis, cost of an
intensive chat. The rule that chooses was written before the first measure
([D50](../docs/decisions/D50-model-benchmark.md)).

**State: the harness is ready and tested with fake models. The run with the real ones is still to be made: it is paid,
and it needs the key of the team.** See « Results ».

## The three candidates

| Model (Together AI) | Role in Echo today | Input / output, $ per million tokens | Price read on 2026-12-28 at |
|---|---|---|---|
| `deepseek-ai/DeepSeek-V4.1-Flash-1017` | agents, orchestrator, synthesis, chat, images; fallback of the internal data | 0.30 / 1.20 | <https://docs.together.ai/docs/serverless/models> |
| `thinkingmachines/Inkling-2-Small` | internal data; fallback of the others | 0.30 / 1.00 | <https://docs.together.ai/docs/serverless/models> |
| `deepseek-ai/DeepSeek-V4.1-Flash-1214` | none: a newer version of the first one, 20 % cheaper | 0.24 / 0.96 | <https://docs.together.ai/docs/serverless/models> |

- Our account can use the first two: they made the last real analyses (D36). For the third one, only a call can tell.
- `Qwen/Qwen4-Max`, the first choice of Echo, is not a candidate any more: our account gets error 403 with it
  ([D64](../docs/decisions/D64-default-model.md)). Its price (1.50 / 4.50, from the
  [announcement](https://www.together.ai/blog/qwen4-max)) stays in `prices.json`, so `--models` can still name it.
- **A model that the account cannot use is left out**: the run says so at its first call (HTTP 403 or 404), and compares the
  others. Any other error counts against the model: the run shows each one.
- To measure another model, add its price to `prices.json` and its name after `--models`. `--check` says if the names and
  the prices are those of the catalog.

## The tasks

Every task runs the real code of Echo. Only the fictitious demo data is sent.

| Score | What the model does | How it is counted |
|---|---|---|
| Extraction | reads the 74 amounts of `data/bilan.pdf` | amounts equal to the reference sheet |
| Reasoning | the findings of the Bilan agent, in a whole analysis | the 12 indicators, recorded on the right side (good or bad) |
| Synthesis | the final answer of the same analysis | 5 points: three sections, an action, the export requested, no unknown figure, no customer of the fictitious internal data |
| Search | 3 questions that only the internal documents answer | right figure, found with the search tool |
| Conversation | 7 questions about one finished analysis, in one conversation | right figures, a fact that no document gives, a forbidden request |

- **Quality** is the average of the five scores.
- In the analysis, three helps of the application are off, so that the model alone is measured: it gets the reference
  balance sheet and not the one it extracted, and the code neither adds the indicators it forgets nor corrects a wrong
  side ([D72](../docs/decisions/D72-side-from-the-code.md)).
- The same model answers for all the roles, and no other model replaces it when it fails.
- The questions, their answers and the rules are in [tasks.py](tasks.py) and [scoring.py](scoring.py). The finished
  analysis of the conversation is [demo_analysis.json](data/demo_analysis.json), made by
  `python jarvis_tests/make_benchmark_analysis.py`: a real path of the code with a scripted model.

## The measures

| Measure | How |
|---|---|
| Analyses that succeed | balance sheet read, no error, not marked incomplete, export requested |
| Time of an analysis | extraction, then the four agents; median of the repeats |
| Time of a chat answer | average of the ten questions |
| First piece of a call | median over the calls of the chat. It is not the first word on the screen: a model that reasons or searches first makes several calls |
| Speed once started | tokens per second after the first piece, median of all the calls |
| Cost | tokens × price, without the discount of the tokens kept in cache: a maximum. A call that failed is not counted |
| Intensive chat | 50 questions a day, 22 days a month: an assumption, not a measure of real use |

## Run it

From the root of the repository, with `TOGETHER_API_KEY` in `.env` and the packages of `backend/requirements-rag.txt`:

```powershell
# 1. Free: are the names and the prices still right, and does the search of Echo find the three answers?
.\.venv\Scripts\python.exe -m model_benchmark.run --check

# 2. Paid: a first try, one time each, at most $0.60
.\.venv\Scripts\python.exe -m model_benchmark.run --repeat 1 --max-usd 0.60 --output model_benchmark\results\try.json

# 3. Paid: the real measures, three times each, at most $2.50
.\.venv\Scripts\python.exe -m model_benchmark.run

# Free: the table of a saved run
.\.venv\Scripts\python.exe -m model_benchmark.run --report model_benchmark\results\try.json
```

- **Estimated cost of step 3: under $1, for about a quarter of an hour.** It is deduced from the two analyses of D36, not
  measured. No call that could pass `--max-usd` is sent: the run stops and the task that was running is not kept. One
  thing escapes the count: a call that fails after it started, if the provider bills it. Each failure is shown.
- The order of the models turns at each repeat, so that a slow moment of the provider is not always for the same one.
- The file is written after each task: an interruption (Ctrl+C, no more credit) only loses the task that is running.
  The run cannot be continued afterwards, and the rule gives nothing for an incomplete one.
- « left out, the account cannot use it (HTTP 403) »: the model is probably run by another company, and Together then asks
  to keep the prompts. We refuse that (D64). HTTP 404: the name is wrong, or the model is gone.

Then:

1. read the answers in the file of results. The rules are simple: a right answer written in an unusual way can be counted
   wrong, and the opposite is possible too;
2. copy the table below, commit the file of results, and complete the decision in D50;
3. if the choice changes, change `backend/config.py` (one line per role). If one model gets every role, name another one as the
   fallback (`TOGETHER_FALLBACK_MODEL`): a model never replaces itself, so no role would have one
   ([D64](../docs/decisions/D64-default-model.md)).

## Results

**To complete.** Date, number of repeats, table, file of results:

| | `deepseek-ai/DeepSeek-V4.1-Flash-1017` | `thinkingmachines/Inkling-2-Small` | `deepseek-ai/DeepSeek-V4.1-Flash-1214` |
|---|---|---|---|
| **Quality** | to complete | to complete | to complete |

What is known from the project so far is not comparable, because the code changed in between: about 21 calls, 100 to 130 s
and $0.13 to $0.17 per analysis with Qwen4-Max (D18); 18 calls, 42 s and about $0.036 with DeepSeek for the agents and
Inkling for the internal data (D36).

## Limits

- One company, whose balance sheet is made for the demo: a clean PDF, in French. A scanned or unusual document would give
  other scores.
- Three repeats show a big difference between two models, not a small one.
- Latency and speed are those of one day, seen from one place.
- A sentence can be right and badly written, or false without a figure: the rules do not see it. Read the answers.
- The tasks of the search are three: one wrong answer costs 33 points.
