# Decisions, one file each

This folder continues [DECISIONS.md](../DECISIONS.md) (D1 to D36), from D37 on: `Dxx-short-name.md`, same format
(context, choice, consequence, limit, alternatives rejected). The list is the content of this folder: there is no index
to keep up to date, so two open pull requests can each add a decision without conflict.

Before taking a number, look at the numbers already used on every branch, including those not merged yet:

```bash
git fetch origin
git log --all --format= --name-only -- docs/decisions
```
