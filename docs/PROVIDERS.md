# Providers: SDK or API, and how to change

Echo can run on two companies that host models: **Together AI** (default) and **Groq**. This page says what is different
between them, what the code hides, and how to go from one to the other. Ticket QUA-08, decision
[D52](decisions/D52-provider-contract.md).

## In short

- The provider is a setting. Changing `LLM_PROVIDER` and the key is enough: the same analysis and the same question give
  the same result on both, when the model writes the same words
  ([test_provider_swap.py](../jarvis_tests/test_provider_swap.py)).
- It works because the agents, the chat and the reading of the balance sheet only call one contract,
  [LLMProvider](../backend/providers/base.py). A test checks that none of them imports the library of a provider, and that
  only `build_chat_llm` (agents/chat.py) names an adapter.
- **SDK or API? We use both, and it does not matter to the rest of the code.** An SDK saves work; the contract is what
  makes a provider replaceable.

## Change the provider

In `.env`, then restart the API:

```
LLM_PROVIDER=together          LLM_PROVIDER=groq
TOGETHER_API_KEY=...           GROQ_KEY=...
```

Only the key of the chosen provider is read, and the one of Together for the voice. The models, their `max_tokens` and the size of the requests follow, with the
defaults of [config.py](../backend/config.py). If `.env` also names a model (`LLM_MODEL`…), change it too: a name of
Together does not exist at Groq.

## SDK or HTTP API?

An **SDK** is the library written by the provider. The **API** is the web address behind it: the SDK only calls it. Both
of our providers follow the format of OpenAI, so the messages and the tools are written once
([openai_format.py](../backend/providers/openai_format.py)).

| | With the SDK: Groq | Without it: Together |
|---|---|---|
| Code | [groq_provider.py](../backend/providers/groq_provider.py), about 200 lines | [together_provider.py](../backend/providers/together_provider.py), about 440 lines, on the standard library (`http.client`) |
| Done for us | authentication, retries that follow `retry-after`, one class per error | nothing |
| Written by us | one more try on `tool_use_failed`, the numbers of a quota error in the log | reading of the stream, three time limits, retries, fallback model, one error per case |
| What we gain | less code, and its updates come with the package | no new package; a time limit between two fragments; errors that never hold a text of the provider |
| What we depend on | the package `groq` and the six it brings (`httpx`, `pydantic`…) | the format of the API: if it changes, we correct it |

Why not the same choice for both? The Groq SDK came first, with part 1 of the project. For Together, our first model
(`Qwen/Qwen4-Max`) only answers in a stream, and we wanted to cut a stream that stops and to forget the reasoning of the model: we had to
read the fragments ourselves, so the SDK would have brought little for one more package.

## What is different, and what the rest of the code sees

### Formats

| | Together | Groq | The rest of the code sees |
|---|---|---|---|
| Answer | a stream of fragments, always (`Qwen/Qwen4-Max` refuses anything else) | one JSON document | `LLMResponse` |
| Call of a tool | its arguments arrive in pieces, joined by their index; the identifier can be missing | whole, with its identifier | `ToolCall`, with an identifier |
| Arguments that are not JSON | possible | possible, or refused by Groq itself (`tool_use_failed`, tried once more) | an error that goes back to the model. Refused twice by Groq: the agent stops, code `UNKNOWN` |
| Reasoning of the model | in `reasoning`, `reasoning_content` or `<think>`: counted, then dropped | turned off (`reasoning_effort: none`, setting `LLM_REASONING_EFFORT`). With another value, a `<think>` block is not removed | nothing, with the default settings |
| Tokens | in the last fragment, if asked with `stream_options` | in the document | `Usage` |

### Errors

The same problem gives the same code, except where the table says otherwise. The React screen shows one sentence per
code; the messages of the API and of Streamlit name the provider for 401 and 429. The codes are those of
[error_translator.py](../backend/services/error_translator.py).

| Status | Meaning | Together | Groq |
|---|---|---|---|
| 401 | wrong key | `AUTH_INVALID` | `AUTH_INVALID` |
| 402 | no credit left | `CREDIT_EXHAUSTED` | not named: `UNKNOWN`, the general message |
| 403 | no access | `MODEL_ACCESS_DENIED`: the model is not allowed for the account | `AUTH_INVALID` |
| 404 | unknown model | `MODEL_NOT_FOUND` | not named: `UNKNOWN`, the general message |
| 413 | request too long | `REQUEST_TOO_LARGE`, also for a 400 that speaks of the context length | `REQUEST_TOO_LARGE` |
| 429 | too many requests | `RATE_LIMIT` | `RATE_LIMIT` |
| 408, 504 | too slow | `PROVIDER_TIMEOUT`, also for 524 and our own time limits | `PROVIDER_TIMEOUT` |
| other 5xx, network cut | not available | `PROVIDER_UNAVAILABLE` | `PROVIDER_UNAVAILABLE` |

| After a failure | Together | Groq |
|---|---|---|
| Tried again | 3 times (`TOGETHER_MAX_RETRIES`), 2 for the chat; never after 400, 401, 402, 403, 404 | 5 times by the SDK, 2 for the chat; never after 400, 401, 402, 403, 404 |
| Then | one call with another model (`LLM_FALLBACK_MODEL`), not after a 429 | the analysis stops, or goes on without this agent |

### Features and limits

| | Together | Groq |
|---|---|---|
| Models in Echo | `deepseek-ai/DeepSeek-V4.1-Flash-1017`, and `thinkingmachines/Inkling-2-Small` for the internal data ([D64](decisions/D64-default-model.md)) | the same for all: `qwen/qwen3.8-27b` |
| Largest request of Interne and Benchmark (no limit for the others) | 32 000 tokens (`TOGETHER_REQUEST_TOKEN_LIMIT`) | 7 000: the free plan counts 8 000 tokens a minute (D9) |
| `max_tokens` | 4 096, last call of an agent included ([D65](decisions/D65-last-answer-limit.md)); chat 2 048 | 4 096; Interne 1 500, Benchmark 1 000, chat 1 024, last call 900 |
| Time limits | 10 s to connect, 60 s between two fragments, 180 s in all | those of the SDK (5 s to connect, 60 s without data) |
| Images (REV-02, [D62](decisions/D62-image-questions.md)) | `deepseek-ai/DeepSeek-V4.1-Flash-1017`; billed 6 404 tokens at most each | `qwen/qwen3.8-27b`, like the chat of part 1; 2 048 tokens each |
| French voice | Kokoro (speech) and Whisper (dictation), chosen in `config.py` | dictation: `whisper-large-v3-turbo`, in the chat of part 1 only. Speech: English and Arabic only, says the subject of the course (October 2026): **to validate** |
| Price | paid per token, about $0.036 per analysis with the default models (D36) | free plan, with quotas per minute and per day (D9, D18) |
| Where the data goes | see « Privacy » in the [README](../README.md) | to Groq |

## Add a third provider

1. `backend/providers/<name>_provider.py`: a subclass of `LLMProvider` with `complete()` and `stream()` (both abstract;
   `stream()` is not used by the agents). If its API follows the format of OpenAI, use `openai_format.py`. Raise the errors
   of [errors.py](../backend/providers/errors.py): they already have a code. Four attributes are read when they exist:
   `params`, `final_max_tokens`, `request_token_limit` (else 7 000, the limit of Groq) and `overrides_spec_max_tokens`
   (`True`: the `max_tokens` of `config.py` replace those of Interne, Benchmark and the chat).
2. `backend/config.py`: its name, the variable of its key, its models and its `max_tokens`.
3. `backend/providers/factory.py`: how it is built, and one line in `build_llm`.
4. The messages that name a provider: `rate_limit_message`, `auth_message` and `setup_error_message`
   ([analysis_view.py](../backend/analysis_view.py)), `chat_rate_limit_message` ([chat.py](../backend/agents/chat.py)), and
   the 402 and 403 of `error_translator.py`. Without it, the API answers « Quota Groq atteint » or « Crédit Together
   épuisé ».
5. `jarvis_tests/test_provider_swap.py`: its settings and its format. The same analysis must give the same result.

Nothing changes in the loop, the prompts, the routes or the React screen.

## Limits

- The test uses one scripted model behind both formats. It proves that the code does not depend on the provider, **not that
  another model analyses as well**: prompts are read differently by each model. That has to be measured.
- The last real analysis with Groq is older than the reading of the balance sheet before the agents (D36). To try again
  before relying on it on the day of the defense: **to validate**.
- The chat of part 1 (`backend/llm_agent.py`, Streamlit) calls the Groq SDK directly, whatever `LLM_PROVIDER` says.
