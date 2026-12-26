// UX-03: what the display model gives the detail panel. v2: origin, inputs, assumptions, LaTeX
// formula, numbers of the sentence, as the contract sends them. v1: nothing invented (no origin,
// no inputs), and its free formula is never taken for LaTeX. Written before the implementation (D13).

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { toReport } from '../../src/report/model.ts'
import type { Report, ReportFinding } from '../../src/report/model.ts'
import type { Finding, Result, ResultV2 } from '../../src/types.ts'
import { readFixtureV2 } from '../paths.ts'

function reportOf(raw: unknown): Report {
  const outcome = toReport(raw)
  if (!outcome.ok) throw new Error(`toReport a refusé le résultat : ${outcome.code}`)
  return outcome.report
}

function all(report: Report): ReportFinding[] {
  return [...report.findings.bad, ...report.findings.good, ...report.findings.action]
}

function byId(report: Report, id: string): ReportFinding {
  const found = all(report).find((f) => f.id === id)
  if (!found) throw new Error(`constat ${id} absent`)
  return found
}

const fixture = () => readFixtureV2() as ResultV2

describe('v2: the fields of the detail panel', () => {
  test('origin as in the contract, for every finding', () => {
    const raw = fixture()
    const report = reportOf(raw)
    for (const finding of raw.findings) assert.equal(byId(report, finding.id).origin, finding.origin, finding.id)
  })

  test('the formula is LaTeX in v2', () => {
    const report = reportOf(fixture())
    assert.equal(byId(report, 'F3').formulaIsLatex, true)
    assert.equal(byId(report, 'F3').formula, fixture().findings.find((f) => f.id === 'F3')!.formula_latex)
  })

  test('inputs and assumptions kept as is', () => {
    const raw = fixture()
    const report = reportOf(raw)
    for (const finding of raw.findings) {
      assert.deepEqual(byId(report, finding.id).inputs, finding.inputs, finding.id)
      assert.deepEqual(byId(report, finding.id).assumptions, finding.assumptions, finding.id)
    }
  })

  test('text_numbers absent: null (not checked), never an empty list', () => {
    const report = reportOf(fixture())
    for (const finding of all(report)) assert.equal(finding.textNumbers, null, finding.id)
  })

  test('text_numbers present: kept as is, an empty list stays empty', () => {
    const raw = fixture()
    const numbers = [{ text: '46', start: 0, end: 2, value: 46, unit: null, status: 'no_source',
      source_refs: [], reason: 'Non trouvé.' }]
    raw.findings = raw.findings.map((f) => {
      if (f.id === 'F5') return { ...f, text_numbers: numbers }
      if (f.id === 'F1') return { ...f, text_numbers: [] }
      return f
    })
    const report = reportOf(raw)
    assert.deepEqual(byId(report, 'F5').textNumbers, numbers)
    assert.deepEqual(byId(report, 'F1').textNumbers, [])
  })
})

describe('v1: nothing invented', () => {
  const finding: Finding = {
    texte: 'Le CA progresse de 19,05 %.',
    source: 'bilan.pdf p.2',
    source_affichee: 'bilan.pdf, page 2',
    chiffre: '19,05 %',
    formule: '(CA N - CA N-1) / CA N-1 × 100',
    agent: 'bilan',
    fictive: false,
  }
  const result: Result = {
    saved: false, saved_notice: null, error: null, incomplete: false, fictitious_agents: [],
    fictitious_notice: null, answer: 'Synthèse.', groups: [{ type: 'bon', title: 'Ce qui va bien', findings: [finding] }],
    pending: [], report_available: false, can_save: true, trace: [], trace_problems: [], llm_calls: 1,
    total_tokens: 10, documents: [],
  }

  test('no origin, no inputs, no assumptions, numbers not checked', () => {
    const [good] = reportOf(result).findings.good
    assert.equal(good.origin, null)
    assert.deepEqual(good.inputs, [])
    assert.deepEqual(good.assumptions, [])
    assert.equal(good.textNumbers, null)
  })

  test('the free formula written by the model is kept, and is not LaTeX', () => {
    const [good] = reportOf(result).findings.good
    assert.equal(good.formula, finding.formule)
    assert.equal(good.formulaIsLatex, false)
  })
})
