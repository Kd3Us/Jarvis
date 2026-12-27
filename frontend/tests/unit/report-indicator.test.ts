// UX-10: the display model carries the indicator of a finding (`indicatorId`), from v1 (optional
// `indicator_id` of the finding JSON, id or null, absent from an older API or a saved file) and
// from v2 (`indicator_id` of CTR-02). indicatorTexts(id, lang) gives its texts, or null for an id
// outside the registry (a CTR-01 line, a benchmark gap, an internal column): nothing is invented.
// Written before the implementation (D13).

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import { indicatorTexts } from '../../src/i18n/indicators.ts'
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

function v1(findings: Array<Finding & Record<string, unknown>>): Result {
  return {
    saved: false, saved_notice: null, error: null, incomplete: false, fictitious_agents: [],
    fictitious_notice: null, answer: 'Synthèse.', report_available: false, can_save: true, trace: [],
    trace_problems: [], llm_calls: 1, total_tokens: 10, documents: [], pending: [],
    groups: [{ type: 'mauvais', title: 'Mauvais', findings }],
  }
}

function v1Finding(extra: Record<string, unknown>): Finding & Record<string, unknown> {
  return {
    texte: 'Les créances clients représentent 79,06 jours de chiffre d\'affaires.', source: 'bilan.pdf',
    source_affichee: 'bilan.pdf', chiffre: '79,06 jours', formule: null, agent: 'bilan', fictive: false, ...extra,
  }
}

describe('v1: the optional indicator_id of the finding JSON', () => {
  test('an id is kept', () => {
    const [finding] = all(reportOf(v1([v1Finding({ indicator_id: 'efficiency.receivables_days' })])))
    assert.equal(finding.indicatorId, 'efficiency.receivables_days')
  })

  test('null, absent (older API, saved file) or not a text: null', () => {
    for (const extra of [{ indicator_id: null }, {}, { indicator_id: 12 }, { indicator_id: '' }]) {
      const [finding] = all(reportOf(v1([v1Finding(extra)])))
      assert.equal(finding.indicatorId, null, JSON.stringify(extra))
    }
  })
})

describe('v2: the indicator_id of CTR-02', () => {
  test('as sent, for every finding of the fixture', () => {
    const raw = readFixtureV2() as ResultV2
    const report = reportOf(raw)
    for (const finding of raw.findings) {
      const shown = all(report).find((f) => f.id === finding.id)
      assert.equal(shown?.indicatorId, finding.indicator_id, finding.id)
    }
  })
})

describe('indicatorTexts', () => {
  test('a registry id: its texts in the language asked', () => {
    const texts = DICTIONARIES as unknown as Record<string, { indicators: Record<string, unknown> }>
    assert.deepEqual(indicatorTexts('efficiency.receivables_days', 'fr'), texts.fr.indicators['efficiency.receivables_days'])
    assert.deepEqual(indicatorTexts('efficiency.receivables_days', 'en'), texts.en.indicators['efficiency.receivables_days'])
  })

  test('null, or an id outside the registry: null', () => {
    for (const id of [null, 'balance_sheet.assets.cash', 'benchmark.receivables_days_gap_vs_sector_median',
      'internal.crm_clients.part_ca_n_pct', 'toString', '__proto__', 'constructor']) {
      assert.equal(indicatorTexts(id, 'fr'), null, String(id))
    }
  })
})
