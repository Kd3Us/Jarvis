# D42. Spoken question: the same prompt, plus the rules of the voice

Same format as [DECISIONS.md](../DECISIONS.md). Ticket VOI-04, on the `spoken` flag of D29.

- **Context**: an answer made to be read (list, sources in parentheses, exact amounts) is long and heavy to listen to.
- **Choice**:
  - `spoken: true` adds [chat_spoken.md](../../backend/prompts/chat_spoken.md) **after**
    [chat.md](../../backend/prompts/chat.md), for the current question only: one to three sentences, 60 words at most,
    two numbers at most, no list nor mark, the source said in the sentence (« d'après la page 3 du bilan »);
  - when the length is not enough, the source and the warnings stay and the rest goes;
  - a number can be rounded with « environ », unless two different numbers would become equal: a gap with the sector
    must not disappear;
  - the variant says which rules it replaces (form, place of the source) and that all the others stay. It repeats the
    rule on demonstration data and changes how a source is said; the other rules of safety are in chat.md only;
  - the settings of the model, the tools, the analysis and the memory do not change.
- **Consequence**: typed and spoken questions share one conversation. The sentence on fictitious data is still added by
  the code when the internal search was used.
- **Tests (written first)**: `test_chat_spoken.py`: only the prompt changes, the switch lasts one question, the route
  gives the flag to the prompt.
- **Limit**: **not tried with a real model.** Rules in a prompt are not guaranteed: an answer can still be long, hold a
  list or a badly rounded number. The real voice (VOI-03, another pull request) cleans the marks but does not shorten
  the text. The 60 words and the two numbers are a first choice, to be adjusted by listening (VOI-08, with the questions
  of VOI-07).
- **Alternatives rejected**: a separate complete prompt (two copies of the rules of safety); cutting the answer in the
  code (a sentence cut in the middle, or a source lost); a second call that rewrites the answer (longer wait, and one more
  place where a figure can change).
