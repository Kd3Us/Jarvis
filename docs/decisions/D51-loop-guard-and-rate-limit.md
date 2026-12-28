# D51. Repeated calls are stopped by their fingerprint, and a 429 makes every thread wait

Same format as [DECISIONS.md](../DECISIONS.md). Ticket QUA-03.

- **Context**: the loop already refused the third identical call and had a maximum of turns, so it never ran for ever. But
  a model could alternate two calls, spend its last turns on refused calls, or make the orchestrator call the same
  specialist again and again: a mission is a sentence, so two calls are never identical. And after a 429, each call
  tried again on its own: the next one did not know that the account had just been refused.
- **Choice, loop guard** ([loop_guard.py](../../backend/agents/loop_guard.py)):
  - a call is known by the **SHA-256 of its tool and arguments**: no argument is kept nor logged;
  - refused: the third identical call, the call that closes a second round (A-B-A-B, A-B-C-A-B-C), and the third call of
    the same specialist by the orchestrator, whatever its mission. A call that failed may be made a second time, even
    inside a cycle;
  - **after two turns whose calls were all refused**, an agent that records findings loses its other tools: it records
    what it has. The orchestrator keeps its tools, because its other agents can still be called. The chat has three
    turns: it never gets there. Same code in the trace as before (`REPEATED_CALL`), so the contract of the API does not
    change.
- **Choice, token bucket** ([rate_limiter.py](../../backend/providers/rate_limiter.py)):
  - one bucket per provider account, shared by the agents, the reading of the balance sheet and the chat: 10 requests at
    once, then 60 a minute (`LLM_REQUESTS_PER_MINUTE`);
  - **a 429 pauses everybody**: for the time told by `retry-after` (30 s at most), else 1 s, 2 s, 4 s, then 8 s. A quota
    that comes back in more than a minute, the one of the day, is not waited for. The requests then leave one by one;
  - a request that would wait more than 60 s gets the usual 429 error, with its readable message.
- **Consequence**: a usual analysis (18 calls in 42 s, D36) never waits. The retries of the providers (JAR-02) stay as they
  are, but the pause is kept from one call to the next. When the account refuses everything, the message comes later than
  before: 39 s instead of 14 s on Together, 71 s instead of 31 s on Groq (fake clock, no `retry-after`). In exchange, a
  refusal of 20 or 35 s no longer stops an analysis on Together: only its balance sheet is not read.
- **Tests (written first)**: `test_loop_guard.py` (24) and `test_rate_limiter.py` (26), with a fake clock, one with real
  threads. The ticket speaks of placeholder tests of a `RateLimiter` to replace: the history of the repository has none.
- **Limit**:
  - 60 a minute is a choice made here, not a figure of a provider. Together gives no figure any more: its dynamic limits were
    [retired](https://docs.together.ai/docs/changelog), but it can still answer 429 or 503 in case of high demand
    ([rate limits](https://docs.together.ai/docs/rate-limits), read on 2026-12-28);
  - the bucket counts requests, not tokens. On Groq the limit that is reached first is the one of tokens per minute (D9);
  - one bucket per process: two computers on the same key do not know each other. The chat of part 1 (`llm_agent.py`) and
    the voice calls (VOI-01, VOI-03) do not go through it;
  - the API sends one request at a time (a question is refused during an analysis). With several callers, as two
    Streamlit sessions, the turn is not first come, first served;
  - the wait for its turn counts in the 180 s given to an answer, and in `ttft_ms` and `total_ms` of its log line.
- **Alternatives rejected**: the framework [OpenJarvis](https://github.com/open-jarvis/openjarvis), where the two ideas
  come from (a big dependency for two small modules); a limit per tool, as it does (our tools read local files, and the
  public APIs are called a few times per analysis); stopping the agent at the first repeated call (a second reading
  after an error is useful).
