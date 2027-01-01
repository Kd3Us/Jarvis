// UX-14: in the card of a finding, what a value is compared with is under it, in small letters, at every width of the screen.
// jsdom computes no layout: this test reads the stylesheet; the real rendering is checked in a browser (as for D27).
// Written before the implementation (D13).

import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { SRC } from '../paths.ts'

const CSS = readFileSync(join(SRC, 'styles', 'components.css'), 'utf-8').replace(/\/\*[\s\S]*?\*\//g, '')

// The declarations of each rule whose selector list contains exactly `selector`, the media queries included
const rules = (selector: string): string[] =>
  [...CSS.matchAll(/([^{}]+)\{([^{}]*)\}/g)]
    .filter((rule) => rule[1].split(',').some((part) => part.trim() === selector))
    .map((rule) => rule[2])

const sizes = (selector: string): number[] =>
  rules(selector).flatMap((rule) => [...rule.matchAll(/font-size\s*:\s*([\d.]+)rem/g)].map((size) => Number(size[1])))

describe('what a value is compared with', () => {
  test('one rule, in rem: small whatever the size of the value', () => {
    assert.equal(rules('.figure__compared').length, 1)
    const [small] = sizes('.figure__compared')
    assert.ok(small <= 1, `${small} rem`)
    assert.ok(sizes('.figure').length >= 2, 'the value has a size for each width of the screen')
    assert.ok(Math.min(...sizes('.figure')) > 1.5 * small)
  })

  // Not a block: the text copied from the card would be cut in two lines (seen in a browser)
  test('on its own lines, under the value, in the same text', () => {
    const [rule] = rules('.figure__compared')
    assert.match(rule, /display\s*:\s*inline-block/)
    assert.match(rule, /(^|;)\s*width\s*:\s*100%/)
  })

  test('none of the colour, of the tight lines and of the tight letters of the value', () => {
    const [rule] = rules('.figure__compared')
    assert.match(rule, /(^|;)\s*color\s*:\s*var\(--muted\)/)
    assert.match(rule, /letter-spacing\s*:\s*0\s*(;|$)/)
    assert.ok(Number(/line-height\s*:\s*([\d.]+)/.exec(rule)?.[1]) >= 1.3)
  })
})
