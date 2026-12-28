# D50. The model is chosen by a rule written before the measures

Same format as [DECISIONS.md](../DECISIONS.md). Ticket QUA-07.

- **Context**: D18 gave the main roles to `Qwen/Qwen4-Max` after a few trials, without comparing the quality of the
  models. Since then D36 has measured an analysis four times cheaper with other models. The choice must be justified with
  measured data.
- **Choice**:
  - a harness in its own folder, [model_benchmark](../../model_benchmark/README.md): it is a tool of the team, the
    application never imports it;
  - three candidates, among the models that the account can use ([D64](D64-default-model.md)). Each one runs alone, for every role, on
    the same five tasks: extraction, financial reasoning, synthesis, document search, conversation about a report;
  - **scores by fixed rules** (expected figures, expected side, expected words), and every answer kept to be read;
  - **the rule of the choice**, written before the first measure:
    1. a model is kept only if every analysis succeeds and if it gets 60 points out of 100 or more at every task;
    2. among those, the models within 5 points of the best quality are considered as good as it;
    3. among these, the cheapest per analysis is chosen. If two cost the same (within 10 %), the fastest;
  - the rule proposes, a person decides, after reading the answers.
- **Decision**: **to complete** after the paid run. Until then the default model is the one of [D64](D64-default-model.md).
- **Consequence**: the result can be made again with one command, and a new model is measured by adding its price.
- **Tests (written first)**: `test_model_benchmark.py`: a right answer gets the full score and a wrong one loses it; the
  model alone is measured; the cost, the times and the choice; no call that could pass the limit of the cost; no real call.
- **Limit**: one company and ten questions; small differences mean nothing. The candidates are measured alone, so a mix
  (one model per role, as today) is not measured. The thresholds (60, 5 points, 10 %) were set while writing the harness, then
  **validated by the project lead on 2026-12-28, before the first run**.
- **Alternatives rejected**: another model as a judge (its opinion changes from one day to the next, costs money, and
  could favour its own family); a public benchmark (it does not say how a model reads a French balance sheet nor how it
  calls our tools); choosing after seeing the results (the rule would follow the preference).
