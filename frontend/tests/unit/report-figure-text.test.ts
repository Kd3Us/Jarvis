// INT-01 (D36): the figure of a v2 finding without a structured value. `value` only carries what the
// code computed or extracted; a figure written by a model, or a comparison with the sector, comes as
// server text in `figure_text`, so the card does not lose it. Written before the implementation (D13).

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { formatFigure, splitComparison } from '../../src/report/format.ts'
import { toReport } from '../../src/report/model.ts'
import type { ReportFinding } from '../../src/report/model.ts'
import { readFixtureV2 } from '../paths.ts'

// F8 of the fixture has no value; F5 has one (79.06 days)
function findingWith(id: string, patch: Record<string, unknown>): ReportFinding {
  const raw = structuredClone(readFixtureV2()) as { findings: Record<string, unknown>[] }
  raw.findings = raw.findings.map((f) => (f.id === id ? { ...f, ...patch } : f))
  const outcome = toReport(raw)
  if (!outcome.ok) throw new Error(`toReport a refusé le résultat : ${outcome.code}`)
  const found = outcome.report.findings.bad.find((f) => f.id === id)
  if (!found) throw new Error(`constat ${id} absent`)
  return found
}

const TEXT = '20,00 % contre une médiane de 20,44 % (exercice 2021), écart -0,44 points'

describe('figure_text of a v2 finding', () => {
  test('no structured value: the text is the figure, shown as sent in both languages', () => {
    const { figure } = findingWith('F8', { figure_text: TEXT })
    assert.deepEqual(figure, { kind: 'text', text: TEXT })
    assert.equal(formatFigure(figure!, 'fr'), TEXT)
    assert.equal(formatFigure(figure!, 'en'), TEXT)
  })

  test('a structured value always wins: the screen formats it in its language', () => {
    const { figure } = findingWith('F5', { figure_text: '79 jours' })
    assert.deepEqual(figure, { kind: 'value', number: 79.06, unit: 'days' })
  })

  test('absent, empty or of a wrong type: no figure, never an empty card or a crash', () => {
    for (const patch of [{}, { figure_text: '' }, { figure_text: '   ' }, { figure_text: null }, { figure_text: 38 }]) {
      assert.equal(findingWith('F8', patch).figure, null, JSON.stringify(patch))
    }
  })
})

// UX-14: the whole comparison had the letters of a single value, nine lines high on a computer
describe('the two parts of a comparison', () => {
  test('the value, then what it is compared with', () => {
    for (const [value, compared] of [
      // The line of the code (Benchmark), then what a model can write
      ['20,00 % ', 'contre une médiane de 20,44 % (exercice 2021), écart -0,44 points'],
      ['96 j ', 'contre 60 j'],
      ['Marge brute de 20 % ', 'contre 25 % en N-1'],
      ['80,54 jours ', 'contre 40,75 jours, soit 785 040 € contre 397 000 €'],
      // Whatever the blanks
      ['0,44 %\u00a0', 'contre\u00a03,13 %'],
      ['12 %  ', 'contre 15 %\nl’année précédente'],
      // A parenthesis is not cut
      ['20 % ', '(contre 25 %)'],
      ['-5 points ', '(20 % contre 25 %)'],
      ['20,00 % (N) ', 'contre 25,00 % (N-1)'],
    ]) {
      assert.deepEqual(splitComparison(value + compared), [value, compared])
    }
  })

  test('no value before « contre », or no comparison: one part', () => {
    for (const text of ['19,05 %', '395 500 €', '1,26', '38 % du chiffre d’affaires', '45 % du CA (3 clients)', '96 j contre',
      '2 jours avant la rencontre du client', '20 %, par contre 5 points de moins', '20 %. Par contre 5 points de moins',
      'contre 60 j', '  contre 60 j', '(20 % contre 25 %)', 'Assurance contre les impayés : 0,3 % du CA', '']) {
      assert.deepEqual(splitComparison(text), [text, ''], text)
    }
  })

  test('a very long text does not block the screen', () => {
    const started = performance.now()
    for (const text of [`1${' '.repeat(200_000)}x`, '1 ('.repeat(100_000), `1 ${'contre'.repeat(50_000)}`]) {
      assert.deepEqual(splitComparison(text), [text, ''])
    }
    assert.ok(performance.now() - started < 1000)
  })
})
