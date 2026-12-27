# Echo frontend

React + TypeScript + Vite screen for the balance sheet analysis. It talks only to the
local API (`backend/api.py`) through the Vite proxy (`/api` → `http://127.0.0.1:8000`).
How to run it: see the root [README](../README.md). API: [docs/API_CONTRACT.md](../docs/API_CONTRACT.md).

```
src/
  App.tsx            state, polling while an analysis runs, layout
  api.ts             calls to the API (X-Echo header on every POST; `?contract=2` on those that return the
                     analysis: the API answers in v2, or in v1 when v2 would say less, INT-01)
  types.ts           JSON types of the contract
  labels.ts          Bon / Mauvais / À faire labels
  components/        drop zone, progress, results, findings ledger, validation, trace
  styles/            tokens (colors, type scale), base, layout, components
```

Rules:

- Text from the model, the PDF or a saved file is rendered as plain text only: no
  `dangerouslySetInnerHTML`, no link or image built from it.
  The LaTeX formulas of v2 findings are rendered by KaTeX with `katex.render()`, which builds DOM
  nodes, `trust: false` (UX-03, D27); `tests/unit/no-raw-html.test.ts` checks the rule.
- Fonts come from `@fontsource` (bundled): nothing is loaded from the Internet at run time.
- Good / bad / to do never rely on color alone: sign (+, −, box) and word.
- Light theme only: the screen is shown on a video projector.

```powershell
npm run dev       # http://127.0.0.1:5173
npm run lint
npm run build
npm run preview   # serves the build on the same address, with the same proxy
```
