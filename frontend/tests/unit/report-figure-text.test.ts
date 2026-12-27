// INT-01 (D36): the figure of a v2 finding without a structured value. `value` only carries what the
// code computed or extracted; a figure written by a model, or a comparison with the sector, comes as
// server text in `figure_text`, so the card does not lose it. Written before the implementation (D13).

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { formatFigure } from '../../src/report/format.ts'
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
