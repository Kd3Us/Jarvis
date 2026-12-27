// KaTeX, loaded on demand (UX-03): imported only by `import()` in Formula.tsx, so Vite puts it, its
// stylesheet and its fonts in a separate chunk (checked by tests/bundle/katex-lazy.test.ts).
//
// The formula comes from the backend (`formula_latex`, CTR-02) and is treated as untrusted:
// - katex.render() builds DOM nodes (no HTML string is parsed, frontend/README.md rule);
// - trust: false: \href, \url, \includegraphics, \htmlClass, \htmlId, \htmlStyle, \htmlData are
//   never honoured;
// - maxExpand and maxSize: no infinite macro, no huge box;
// - throwOnError: an invalid formula throws, and Formula.tsx shows its message instead.

import katex from 'katex'
import 'katex/dist/katex.min.css'
import './katex-overrides.css'

export const MAX_FORMULA_LENGTH = 500

export function renderFormula(latex: string, element: HTMLElement): void {
  if (latex.length > MAX_FORMULA_LENGTH) throw new Error('formule trop longue')
  element.replaceChildren()
  try {
    katex.render(latex, element, {
      displayMode: true,
      output: 'htmlAndMathml',
      throwOnError: true,
      trust: false,
      strict: 'ignore',
      maxExpand: 100,
      maxSize: 10,
    })
  } catch (error) {
    // Nothing half rendered stays on the screen
    element.replaceChildren()
    throw error
  }
}
