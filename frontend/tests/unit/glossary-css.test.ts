// UX-10: a glossary term is a button inside a sentence. Its touch target is at least 44 × 44 px, but
// it must not push the lines of the sentence apart: the term itself keeps the box of the text (no
// vertical padding, no height, no inline-block), and the target is an absolutely positioned
// ::after, which takes no room in the line. jsdom computes no layout: this test reads the
// stylesheet; the real rendering is checked in a browser (as for D27).
// Written before the implementation (D13).

import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { SRC } from '../paths.ts'

const CSS = readFileSync(join(SRC, 'styles', 'components.css'), 'utf-8').replace(/\/\*[\s\S]*?\*\//g, '')

// The declarations of every rule whose selector list contains exactly `selector`
function declarations(selector: string): string {
  const found: string[] = []
  for (const match of CSS.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const selectors = match[1].split(',').map((part) => part.trim())
    if (selectors.includes(selector)) found.push(match[2])
  }
  return found.join(';')
}

describe('glossary term: a 44 px target that does not move the lines', () => {
  test('the term has its own rule, positioned for its target', () => {
    const term = declarations('.glossary-term')
    assert.ok(term.length > 0, 'aucune règle .glossary-term dans components.css')
    assert.match(term, /position\s*:\s*relative/)
  })

  test('the term adds nothing to the height of the line', () => {
    const term = declarations('.glossary-term')
    // A zero padding or margin resets the button: it removes, it adds nothing
    const NOT_ZERO = '(?!\\s*0(px)?\\s*(;|$))'
    for (const pattern of [new RegExp(`(^|;)\\s*padding(-top|-bottom|-block)?\\s*:${NOT_ZERO}`), /(min-|max-)?height\s*:/,
      /line-height\s*:/, /display\s*:\s*(inline-)?(block|flex|grid)/,
      new RegExp(`(^|;)\\s*margin(-top|-bottom|-block)?\\s*:${NOT_ZERO}`), /font-size\s*:/]) {
      assert.doesNotMatch(term, pattern)
    }
  })

  test('the target is an absolute ::after of at least 44 × 44 px', () => {
    const target = declarations('.glossary-term::after')
    assert.match(target, /position\s*:\s*absolute/)
    assert.match(target, /min-height\s*:\s*44px/)
    assert.match(target, /min-width\s*:\s*44px/)
  })

  // On a narrow screen a 44 px target covers a part of the lines above and below: without its own
  // layer, a tap on the text of a term opened the definition of its neighbour (seen in a browser).
  test('the visible text of a term is above the targets of its neighbours', () => {
    const layerOf = (selector: string) => Number(/z-index\s*:\s*(-?\d+)/.exec(declarations(selector))?.[1])
    const text = declarations('.glossary-term::before')
    assert.match(text, /position\s*:\s*absolute/)
    assert.match(text, /inset\s*:\s*0/)
    assert.ok(layerOf('.glossary-term::before') >= 1)
    // A layer on the target, or on the term (its target would follow), would cancel it
    assert.doesNotMatch(declarations('.glossary-term::after'), /z-index/)
    assert.doesNotMatch(declarations('.glossary-term'), /z-index/)
    // Still under the decision bar and the chat, which cover the page
    for (const bar of ['.decision', '.chat-tab']) assert.ok(layerOf('.glossary-term::before') < layerOf(bar), bar)
  })
})
