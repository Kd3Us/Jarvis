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
| In review | Its pull request is open, or only a check by hand is left (a real model, a microphone, a look at the screen) | The author |
| Done | **Its pull request is merged into `develop`** and « Done when » is met (a card with nothing to merge, like a rehearsal: « Done when » is enough) | Whoever merges |

- **Never start a card whose « Needs » are not all Done**, even when the code seems independent: it would depend on
  code that can still change.
- Take the first free card of Ready, P0 before P1 before P2. Add yourself as a member: a card without a member is free.
- When a card goes to Done, read its « Unlocks » line and move to Ready the cards that no longer wait for anything.
  When you write a new card, add its id to the « Unlocks » line of every card it needs.
- A question that stops the work is written as a comment on the card. If you leave the card, move it back to Ready and
  remove yourself from its members.

### Card template

The title is the ticket id and a short name: `UX-11 - Bank-ready report view`.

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
- One branch per ticket: `type/TICKET-ID-short-name`, for example `feat/UX-11-bank-report`.

Types: `feat`, `fix`, `chore`, `docs`, `test`, `ci`, `refactor`.

```bash
git fetch origin
git checkout --no-track -b feat/UX-11-bank-report origin/develop
# then, after the commits:
git push -u origin HEAD
```

`--no-track` matters: without it the branch follows `develop`, a plain `git push` fails, and the command git then
proposes would push to `develop`.

Never commit to `main` or `develop`. Never start a branch from another ticket branch: its changes would enter your
pull request. If `develop` moved, merge it into your branch (no rebase and no force push on a branch already pushed).

## Commits

`type(TICKET-ID): short sentence, imperative`. We write the tests first (decision D13), so a ticket with code has two
commits or more:

1. `test(UX-11): describe the bank report`: the tests, run once to see them fail;
2. `feat(UX-11): add the printable report for the bank`: the code that makes them pass.

A ticket with documents only has one `docs(TICKET-ID): ...` commit.

## Pull requests

1. **The base is `develop`. Check it before you open the pull request, and again after**: GitHub proposes `main` by
   default, and some went there by mistake.
2. Title: `type(TICKET-ID): short description`, so the board and the history can be matched. Replace the title GitHub
   proposes: with several commits, it is the name of the branch.
3. Description: the three sections of the template, and nothing else.
   - `## What`: what changes for the user or for the next developer;
   - `## Checks`: the commands run and their result, and every existing test that was changed, with the reason;
   - `## Limits`: what is not done, not tested or to be decided.
4. **Everything on GitHub is in English**: branches, commits, titles, descriptions, comments. The texts of the screen
   exist in French and in English.
5. Wait for a green CI: ruff, pytest, frontend build and tests, gitleaks.
6. The author does the checks by hand (real model, microphone, screen). If they cannot, the pull request says who does,
   and stays a draft until then.
7. **No approval by a second person is asked for** (see below). The project lead (`Kd3Us`) reads the changes and the « Limits »,
   and does the checks by hand that are left.
8. The project lead merges. Use a merge commit (it keeps the test commit before the code commit), delete the branch, move
   the card.

### Who approves: no second reviewer for now

Decided by the project lead on 2026-12-28. [.github/CODEOWNERS](.github/CODEOWNERS) and the settings of the repository stay as
they are. GitHub still asks for one approval on `develop`, and nobody can approve their own pull request: the project lead merges
with the rights of the owner, which do not wait for it. What replaces a second reader: the tests written first, a green CI, and
« Limits » that say what nobody has checked.

**If a second reviewer is chosen later**, the repository owner writes `* @Kd3Us @second-account` in CODEOWNERS. Both accounts in
the same change: with one alone, nobody could approve the pull requests of the project lead.

Two settings, that only the owner can change, would help with or without a second reviewer:

- in the protection of `develop`, require the CI checks `lint`, `test`, `frontend` and `secrets`: today a pull request
  with a red CI can be merged;
- make `develop` the default branch. GitHub then proposes the right base, and shows this page and the pull request
  template of `develop` (it always takes them from the default branch, `main` today).

## Definition of Done

- [ ] Every line of « Done when » is met.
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
pull requests can then add a decision without conflict. Take the highest number plus one, the branches not merged yet
included, and give the ticket id. If two pull requests took the same number, the second one merged changes its own.
A card that says « in docs/DECISIONS.md » means this folder.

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

- Never commit an API key or a token. Use `.env` (ignored by git) and keep `.env.example` up to date, with empty keys.
- If a key is pushed by mistake, revoke it immediately. Removing it from the repository is not enough.
- No new dependency without the agreement of the team.

## Issues

The tickets live on the board. For a bug found by someone outside the team, use the issue templates and give the
ticket id when there is one.
