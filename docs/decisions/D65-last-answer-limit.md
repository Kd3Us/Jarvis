# D65. The last answer of an agent has as much room as the others on Together

Same format as [DECISIONS.md](../DECISIONS.md). Ticket QUA-09, decided by the project lead on 2026-12-28. Changes one value of D18.

- **Context**: at its last turn, an agent can only record its findings (D19). On Together this answer could hold 2,048 tokens, against
  4,096 for the others. Of 6 real analyses run by the project lead on 2026-12-28, 2 ended as « Analyse partielle »: the answer of the
  Interne agent at its 8th and last turn stopped in the middle, so its findings could not be read. An answer of this kind was
  measured at 2,405 tokens.
- **Choice**: 4,096 tokens for this answer too (`"final"` in [config.py](../../backend/config.py)). Groq keeps 900: a request has 7,000
  tokens there, answer included (D15). `LLM_MAX_TOKENS_FINAL` still decides when it is set, for Groq too: 4,096 is too much there.
- **Result**: with this value, 5 real analyses out of 5 were complete. Only one of them went to the last turn.
- **Effect on the budget of a request**: Interne and Benchmark send 32,000 tokens at most, prompt and answer
  (`TOGETHER_REQUEST_TOKEN_LIMIT`). The prompt of their last call can take 27,904 of them instead of 29,952, like the calls before it.
  Forecast of the last request of Interne, with its real tables, a scripted model and 3,900 characters for each search in the notes:

  | What the agent did before | With 2,048 | With 4,096 |
  |---|---|---|
  | Everything read once, then 36 calculations | 12,827 | 14,875 |
  | The three reading tools used again at each turn | 20,991 | 23,039 |
  | The same, with 4,000 characters of text in each answer | 30,325 | 32,373, so 18 of the 21 results are cut: 18,620 |

  These are estimates (characters / 3). The real count of this agent was about 30 % higher on Groq (D15): the first two lines would
  still be under the limit.
- **What it costs in room**: a very long conversation reaches the limit a little sooner. The old results are then cut to 200 characters, as
  for any other call, and the agent records from what it wrote and from its last results. When this is not enough the call is not sent
  and the analysis is partial: with this scripted model, from about 10,500 characters of text in each answer, against 11,400 before. A
  real call sends about 4,500 tokens on average (D36).
- **Price**: only the tokens written are paid, so less than $0.003 more for a last answer (2,048 tokens at $1.20 per million at most,
  [prices](../../model_benchmark/prices.json)). A cut answer is paid for and brings nothing, and the agent then runs a second time (QUA-02).
- **Limits**: only one real analysis has used the last turn with this value. An answer over 4,096 tokens is still cut: the agent runs a
  second time and, if that fails too, the report says « Analyse partielle ». `LLM_MAX_TOKENS_FINAL` can be raised further.
- **Alternatives rejected**: more turns (the agent had enough of them, its answer was cut); shorter findings, asked in the prompt (a
  prompt cannot guarantee a length); a higher limit for the request (real prompts are far from it).
- **Tests (written first)**: `test_provider_budget.py` (an answer of 2,405 tokens at the 8th turn with both values, a very long
  history), `test_config_models.py`, `test_provider_factory.py`.
