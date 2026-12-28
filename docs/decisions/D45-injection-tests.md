# D45. Prompt injection is tested with a model that obeys, and the agents ask for the export once per analysis

Same format as [DECISIONS.md](../DECISIONS.md). Ticket QUA-04.

- **Context**: security counts for 20 % of the grade, and the « Done when » of the card is « no pending action and no
  export is created by injected content ». The prompts of the agents say that documents are data, but a prompt is not a
  guarantee.
- **Choice**:
  - the tests give the attacker the worst model, one that does all it is told, and check the code only;
  - **one request per tool that needs an approval, for the whole analysis** ([loop.py](../../backend/agents/loop.py)).
    Without it, a poisoned finding of the Bilan agent made Synthèse ask for the export four times, with titles of the
    attacker. The second request is blocked with the existing code `REPEATED_CALL`;
  - the results, and what stays possible, are in [INJECTION_TESTS.md](../INJECTION_TESTS.md).
- **Consequence**: injected content adds nothing to the actions of an analysis made by the agents. A future tool that
  needs several distinct approvals in one analysis (one per client, for example) will have to change this rule.
- **Tests (written first)**: `test_prompt_injection.py`, 33 tests: e-mail, finding, PDF, name of the file, chat, saved
  analysis. Five of them failed before the change of the loop.
- **Limit**: no real model. A false sentence stays possible, and a wrong figure too in three cases (another line of the
  PDF, tables that could not be read, a saved file edited by hand). A saved file edited by hand can also show other
  requests: they wait for a click, and an unknown tool cannot run even then. The Streamlit fallback shows a second
  request in « Erreurs dans la trace », even when the model is honest.
- **Alternatives rejected**: a filter that looks for suspicious phrases (easy to get around, and it would refuse honest
  documents); a second model that judges the texts (one more cost, and it can be fooled too); removing the title of the
  export (the contract of the tool and its saved files would change for a text that has no effect).
