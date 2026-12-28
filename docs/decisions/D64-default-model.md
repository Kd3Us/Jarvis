# D64. The default model is one that the account can use without letting the provider keep the prompts

Same format as [DECISIONS.md](../DECISIONS.md). Ticket QUA-07, decided by the project lead on 2026-12-28. Replaces the main model of D18.
The rule of [D50](D50-model-benchmark.md), which will choose the final one, does not change.

- **Context**: since D18, four roles use `Qwen/Qwen4-Max` by default: the agents, the orchestrator, the synthesis and the chat. The account of
  the project now gets error 403 with it. Together refuses the models that another company runs (« passthrough ») while « Prompt storage »
  is off; when it is on, Together keeps the prompts and the answers
  ([documentation](https://docs.together.ai/docs/serverless-models), read on 2026-12-28). Qwen4-Max is probably one of these models: no page
  says it by name.
- **Choice: « Prompt storage » stays off.** What the users send matters more than this model.
- **Choice: `deepseek-ai/DeepSeek-V4.1-Flash-1017` for the four roles.** It is the model of the last two real analyses
  ([D36](../DECISIONS.md)): 21 points out of 21 in the [checklist](../CHECKLIST_INT-01.md), 42 s, about $0.036 against $0.13 to $0.17 with
  Qwen4-Max. Whoever already has it in `LLM_MODEL` sees one change only: the fallback, below.
- **This choice is provisional.** The model was taken because it works, not because it won. The paid comparison of D50 decides.
- **The fallback model.** It was the same DeepSeek, and a model cannot replace itself. When it fails, the research model
  (`thinkingmachines/Inkling-2-Small`) answers once instead. The research role keeps DeepSeek as its fallback, and `LLM_FALLBACK_MODEL` still
  decides when it names another model, or none. If one model had every role, nobody would answer in its place: another fallback would
  have to be named.
- **The comparison only counts the models that the account can use.**
  - Three candidates: the two models of Echo, and `deepseek-ai/DeepSeek-V4.1-Flash-1214`, a newer version of the first one, 20 % cheaper.
    Echo has never used it, so its access is not known.
  - A model refused at its first call (403 or 404) is left out and named in the results. Before, it got zero everywhere, as if it had
    answered badly.
  - The rule is the same: 60 points at every task, five points under the best, 10 % on the price.
- **Consequences**: one model less to justify, since the agents, the chat and the images now use the same one. The message of an
  error 403 says to choose another model, no longer to look for the « passthrough » option. The screen announces less than
  two minutes for an analysis (42 s and 118 s measured), no longer two to three.
- **Tests (written first)**: `test_config_models.py`, `test_provider_factory.py`, `test_model_benchmark.py`, `test_together_errors.py`.
- **Limit**: tried for real on the demo balance sheet only. A smaller model may follow the instructions less well: the comparison will show
  it. Inkling was never tried for real as a replacement of the agents or of the chat. And nobody noted if « Prompt storage » was off
  on 2026-12-27: the next real analysis has to confirm that the default models work without it.
- **Alternatives rejected**: turn « Prompt storage » on (the promise about the data would stop at the door of the provider); keep Qwen4-Max as
  the default and ask everybody to change the `.env` (Echo would fail at its first call); take the newest DeepSeek without having tried it.
