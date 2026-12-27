# Contributing to Echo

How we work together: the board, the branches, the pull requests, and what « done » means. This page and the board
must be enough to take a ticket without asking the project lead.

## The board

[Echo - Backlog janvier 2027](https://trello.com/b/kuDy6eWM/echo-backlog-janvier-2027). One card, one ticket.

| Column | A card is here when | Who moves it |
|---|---|---|
| Blocked | At least one ticket of its « Needs » line is not Done | Nobody: it waits |
| Ready | **Every ticket of its « Needs » line is Done** (or the line says « none ») | Whoever finishes the last of these tickets |
| In progress | Someone works on it and is a member of the card | That person, before the first commit |
| In review | Its pull request is open, or the check left needs a person (a real model, a microphone, a look at the screen) | The author |
| Done | **Its pull request is merged into `develop`** and « Done when » is met | Whoever merges |

- **Never start a card whose « Needs » are not all Done**, even when the code seems independent: it would depend on
  code that can still change.
- Take the first free card of Ready, P0 before P1 before P2. Add yourself as a member: a card without a member is free.
- When a card goes to Done, read its « Unlocks » line and move to Ready the cards that no longer wait for anything.
- A question that stops the work is written as a comment on the card. The card goes back to Ready if you leave it.

### Card template

The title is the ticket id and a short name: `UX-11 - Printable summary for the bank`.

```text
**P0** | size S (half a day) | E0 epic name | story: Story name

**Goal:** Why this ticket exists, in one sentence.

**Input:** What exists already: files, contracts, decisions.

**Output:** What must exist at the end: route, screen, file.

**Needs (must be Done before starting):** CTR-02, INT-01   (or: none, can start now)

**Unlocks:** UX-05   (or: nothing)

**Done when:**
- A fact someone else can check.
- The test that proves it.
```

Sizes: S is half a day, M one day, L two days. P0: needed for the defense; P1: if time allows; P2: bonus.

## Branches

- `main`: stable, ready for the demo. Updated from `develop` only.
- `develop`: every ticket branch starts from it and comes back to it.
- One branch per ticket: `type/TICKET-ID-short-name`, for example `feat/UX-11-bank-summary`.

Types: `feat`, `fix`, `chore`, `docs`, `test`, `ci`, `refactor`.

```bash
git fetch origin
git checkout -b feat/UX-11-bank-summary origin/develop
```

Never commit to `main` or `develop`. Never start a branch from another ticket branch: its changes would enter your
pull request. If `develop` moved, merge it into your branch (no rebase and no force push on a branch already pushed).

## Commits

`type(TICKET-ID): short sentence, imperative`. We write the tests first (decision D13), so a ticket with code has two
commits or more:

1. `test(UX-11): describe the bank summary`: the tests, seen failing;
2. `feat(UX-11): add the printable summary for the bank`: the code that makes them pass.

A ticket with documents only has one `docs(TICKET-ID): ...` commit.

## Pull requests

1. **The base is `develop`. Check it before you open the pull request, and again after**: GitHub proposes `main` by
   default, and some went there by mistake.
2. Title: `type(TICKET-ID): short description`, so the board and the history can be matched.
3. Description: the three sections of the template, and nothing else.
   - `## What`: what changes for the user or for the next developer;
   - `## Checks`: the commands run and their result, and every existing test that was changed, with the reason;
   - `## Limits`: what is not done, not tested or to be decided.
4. **Everything on GitHub is in English**: branches, commits, titles, descriptions, comments. The texts of the screen
   exist in French and in English.
5. Wait for a green CI: ruff, pytest, frontend build and tests, gitleaks.
6. A pull request that waits for a check by a person stays a draft until it is done.
7. Merge with a merge commit (it keeps the test commit before the code commit), delete the branch, move the card.

### Who can approve

One approval, by someone who did not write the code. Today only the project lead gives it, so nobody can approve the
lead's own pull requests. A second reviewer is allowed to approve pull requests into `develop`. **Still to do by the
repository owner**, because only they can:

- name this person in [.github/CODEOWNERS](.github/CODEOWNERS). A line needs a path, then accounts
  (`* @first-account @second-account`); today its only line has no path, so it names no owner;
- update the protection of `develop` in the settings of the repository.

## Definition of Done

- [ ] Every line of « Done when » is met, or the pull request says which one waits for a person.
- [ ] The tests were written first, and all the tests pass: `pytest`, `npm test`.
- [ ] No check was removed from an existing test. Every changed test is listed in the pull request.
- [ ] `ruff check .`, `npm run build` and `npm run lint` pass. The CI is green.
- [ ] **A contract changed? Its document and its schema changed in the same pull request**:
  [docs/API_CONTRACT.md](docs/API_CONTRACT.md), [docs/schemas/](docs/schemas/).
- [ ] A choice someone could question is written as a decision (see below).
- [ ] No secret, no `.env`, no real company data.
- [ ] The pull request is merged into `develop`, not into `main`.

## Decisions

D1 to D36 are in [docs/DECISIONS.md](docs/DECISIONS.md). **From D37 on, one file per decision** in `docs/decisions/`,
named `Dxx-short-name.md`, with the same format: context, choice, consequence, limit, alternatives rejected. Two open
pull requests can then add a decision without conflict. Take the next free number, the open branches included, and
give the ticket id.

## Local checks before pushing

From the repository root (Windows PowerShell, see README « Checks »):

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest -q
cd frontend
npm ci
npm run build
npm test
npm run lint
npm audit
cd ..
```

`npm test` needs the build done just before it.

## Secrets

- Never commit an API key or a token. Use `.env` (ignored by git) and keep `.env.example` up to date, with empty values.
- If a key is pushed by mistake, revoke it immediately. Removing it from the repository is not enough.
- No new dependency without the agreement of the team.

## Issues

The tickets live on the board. For a bug found by someone outside the team, use the issue templates and give the
ticket id when there is one.
