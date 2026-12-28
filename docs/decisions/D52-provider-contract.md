# D52. A provider is replaceable because of the contract, with or without its SDK

Same format as [DECISIONS.md](../DECISIONS.md). Ticket QUA-08.

- **Context**: Echo has two providers since D18, one called with its SDK and one with its HTTP API. Two questions come back:
  should a program use the SDK or the API, and can the provider really be changed?
- **Choice**:
  - keep both ways. The agents, the chat and the extraction call the contract `LLMProvider`, and read four settings of the
    provider when it has them ([PROVIDERS.md](../PROVIDERS.md), « Add a third provider »);
  - prove it with a test: **the same analysis and the same question run on each provider, with only the settings changed**.
    The network is replaced under the two libraries, so the real SDK and the real reading of the stream are tested;
  - list the differences in one page, [PROVIDERS.md](../PROVIDERS.md), and check in the tests the errors that only one
    provider names.
- **Consequence**: if Together stops on the day of the defense, two lines of `.env` are enough to ask Groq instead, without
  the French voice. To validate with a real analysis before that day: the free plan of Groq counts 8 000 tokens a minute.
- **Tests**: `test_provider_swap.py`, 17 tests. They describe the code that already existed: only the page is new.
- **Limit**: a scripted model answers in both cases. The quality of the models is not compared here, and no real call was
  made to Groq for this ticket.
- **Alternatives rejected**: the OpenAI SDK for both providers (one more package, for a format that is already
  written once); a library that speaks to every provider, such as LiteLLM (a big dependency for two providers).
