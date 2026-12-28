// UX-09: the pure part of the simulation panel: the changes sent to the API, how they are written, and the gap between
// a real and a simulated margin. The margins themselves are computed by the server only. Written first (D13).

import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import { LEVERS, MAX_CHANGE, NO_CHANGE, changed, gapInPoints, signedPercent } from '../../src/simulation.ts'
import { SRC } from '../paths.ts'

const norm = (text: string | null) => (text ?? '').replace(/[\u00a0\u202f]/g, ' ')

describe('the changes', () => {
  test('four levers, all at zero at first', () => {
    assert.deepEqual(NO_CHANGE, { selling_price_pct: 0, volume_pct: 0, purchase_cost_pct: 0, other_costs_pct: 0 })
    assert.deepEqual(Object.keys(NO_CHANGE), [...LEVERS])
    assert.equal(changed(NO_CHANGE), false)
    assert.equal(changed({ ...NO_CHANGE, volume_pct: -1 }), true)
  })

  test('within what the server accepts (services/simulation.py: 50 % at most)', () => {
    assert.ok(MAX_CHANGE > 0 && MAX_CHANGE <= 50)
  })

  test('always with a sign, in the language of the screen', () => {
    assert.equal(norm(signedPercent(3, 'fr')), '+3 %')
    assert.equal(norm(signedPercent(-12, 'fr')), '-12 %')
    assert.equal(norm(signedPercent(0, 'fr')), '0 %')
    assert.equal(norm(signedPercent(3, 'en')), '+3%')
  })
})

describe('the gap between the two margins', () => {
  test('in points, with its sign', () => {
    assert.equal(norm(gapInPoints(20, 22.33, 'fr')), '+2,33 points')
    assert.equal(norm(gapInPoints(0.9, -1.22, 'fr')), '-2,12 points')
    assert.equal(norm(gapInPoints(20, 21, 'fr')), '+1 point')
    assert.equal(norm(gapInPoints(20, 21.6, 'en')), '+1.6 points')
    assert.equal(gapInPoints(20, 20, 'fr'), null)
    // French: plural from 2, as `isPluralValue`
    assert.equal(norm(gapInPoints(20, 21.6, 'fr')), '+1,6 point')
    assert.equal(norm(gapInPoints(20, 18, 'fr')), '-2 points')
  })
})

test('a printed page has no simulated figure', () => {
  const css = readFileSync(join(SRC, 'styles', 'simulation.css'), 'utf-8')
  assert.match(css, /@media print\s*\{\s*\.simulation\s*\{\s*display:\s*none/)
})

describe('the words', () => {
  test('every lever has its name and its help in both languages', () => {
    for (const lang of ['fr', 'en'] as const) {
      for (const lever of LEVERS) {
        assert.ok(DICTIONARIES[lang].simulation.levers[lever].name)
        assert.ok(DICTIONARIES[lang].simulation.levers[lever].help)
      }
    }
  })
})
