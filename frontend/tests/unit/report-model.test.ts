// UX-01: the display model of the report, built from a v1 result (served by the API today)
// or a v2 result (CTR-02, the fixture). The tabs only read this model.

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { toReport } from '../../src/report/model.ts'
import type { Report } from '../../src/report/model.ts'
import type { Finding, FindingGroup, Result } from '../../src/types.ts'
import { readFixtureV2 } from '../paths.ts'

function reportOf(raw: unknown): Report {
  const outcome = toReport(raw)
  if (!outcome.ok) throw new Error(`toReport a refusé le résultat : ${outcome.code}`)
  return outcome.report
}

const ids = (report: Report, kind: 'bad' | 'good' | 'action') => report.findings[kind].map((f) => f.id)

// --- v1 ---------------------------------------------------------------------------------------

function v1Finding(texte: string, extra: Partial<Finding> = {}): Finding {
  return {
    texte,
    source: 'bilan.pdf p.1',
    source_affichee: 'bilan.pdf, page 1',
    chiffre: null,
    formule: null,
    agent: 'bilan',
    fictive: false,
    ...extra,
  }
}

function v1Result(answer: string, overrides: Partial<Result> = {}): Result {
  const groups: FindingGroup[] = [
    { type: 'bon', title: 'Ce qui va bien', findings: [v1Finding('Le CA progresse.', { chiffre: '19,05 %', formule: '(A-B)/B*100' })] },
    {
      type: 'mauvais',
      title: 'Ce qui va mal',
      findings: [
        v1Finding('La trésorerie est faible.', { chiffre: '12 000 €' }),
        v1Finding('Un client pèse 38 %.', { agent: 'interne', fictive: true, source_affichee: 'DONNÉES FICTIVES — crm_clients.csv' }),
      ],
    },
    { type: 'action', title: 'Quoi faire', findings: [v1Finding('Relancer les factures.', { agent: 'synthese' })] },
  ]
  return {
    saved: false,
    saved_notice: null,
    error: null,
    incomplete: false,
    fictitious_agents: ['interne'],
    fictitious_notice: 'Données fictives : interne',
    answer,
    groups,
    pending: [{ index: 0, agent: 'synthese', tool: 'exporter_rapport', arguments: '{"format": "markdown"}', status: 'en attente' }],
    report_available: false,
    can_save: true,
    trace: [{ number: 1, agent: 'bilan', event: 'tool', tool: 'calculer', arguments: '{}', duration_ms: 12 }],
    trace_problems: ['outil x : erreur'],
    llm_calls: 7,
    total_tokens: 12345,
    documents: [{ name: 'bilan.pdf', pages: 2 }],
    ...overrides,
  }
}

const SYNTHESIS = "## Ce qui va bien\n\nLe CA progresse.\n\n## Ce qui va mal\n\nLa trésorerie est faible."
const CODE_LIMITS = "## Limites\n\nCode NAF non officiel.\n\nDonnées fictives : interne."

describe('v1 result', () => {
  test('is recognised as v1 and its groups become the three kinds, in their order', () => {
    const report = reportOf(v1Result(SYNTHESIS))
    assert.equal(report.version, 1)
    assert.deepEqual(report.findings.bad.map((f) => f.text), ['La trésorerie est faible.', 'Un client pèse 38 %.'])
    assert.deepEqual(report.findings.good.map((f) => f.text), ['Le CA progresse.'])
    assert.deepEqual(report.findings.action.map((f) => f.text), ['Relancer les factures.'])
  })

  test('keeps every v1 field of a finding: figure, formula, displayed source, agent, fictitious', () => {
    const report = reportOf(v1Result(SYNTHESIS))
    const good = report.findings.good[0]
    assert.deepEqual(good.figure, { kind: 'text', text: '19,05 %' })
    assert.equal(good.formula, '(A-B)/B*100')
    assert.deepEqual(good.sources, [{ type: 'text', text: 'bilan.pdf, page 1' }])
    assert.equal(good.agent, 'bilan')
    assert.equal(good.fictitious, false)

    const fictive = report.findings.bad[1]
    assert.equal(fictive.fictitious, true)
    assert.deepEqual(fictive.sources, [{ type: 'text', text: 'DONNÉES FICTIVES — crm_clients.csv' }])
    assert.equal(report.findings.action[0].figure, null)
  })

  test('gives every finding a distinct id', () => {
    const report = reportOf(v1Result(SYNTHESIS))
    const all = [...ids(report, 'bad'), ...ids(report, 'good'), ...ids(report, 'action')]
    assert.equal(new Set(all).size, all.length)
  })

  test('loses nothing the validation, the chat, the export and the trace need', () => {
    const result = v1Result(SYNTHESIS)
    const report = reportOf(result)
    assert.deepEqual(report.pending, result.pending)
    assert.equal(report.reportAvailable, false)
    assert.equal(report.canSave, true)
    assert.deepEqual(report.trace, result.trace)
    assert.deepEqual(report.traceProblems, result.trace_problems)
    assert.deepEqual(report.documents, result.documents)
    assert.deepEqual(report.fictitiousAgents, ['interne'])
    assert.equal(report.saved, false)
    assert.equal(report.savedNotice, null)
    assert.equal(report.error, null)
    assert.equal(report.incomplete, false)
  })

  test('keeps the decision statuses as served (en attente, approuvée, rejetée)', () => {
    const pending = [
      { index: 0, agent: 'synthese', tool: 'exporter_rapport', arguments: '{}', status: 'approuvée' as const },
      { index: 1, agent: 'synthese', tool: 'exporter_rapport', arguments: '{}', status: 'rejetée' as const },
    ]
    const report = reportOf(v1Result(SYNTHESIS, { pending, report_available: true }))
    assert.deepEqual(report.pending.map((a) => a.status), ['approuvée', 'rejetée'])
    assert.equal(report.reportAvailable, true)
  })

  test('keeps the error and the partial flag', () => {
    const error = { code: 'RATE_LIMIT', message: 'Trop de demandes.' }
    const report = reportOf(v1Result('', { error, incomplete: true }))
    assert.deepEqual(report.error, error)
    assert.equal(report.incomplete, true)
    assert.deepEqual(report.limits, [])
  })

  test('with three empty groups: three empty lists, no refusal', () => {
    const result = v1Result(SYNTHESIS)
    result.groups = result.groups.map((g) => ({ ...g, findings: [] }))
    const report = reportOf(result)
    assert.deepEqual(report.findings, { bad: [], good: [], action: [] })
  })

  test('with a missing group: an empty list for that kind', () => {
    const result = v1Result(SYNTHESIS)
    result.groups = result.groups.filter((g) => g.type !== 'action')
    assert.deepEqual(reportOf(result).findings.action, [])
  })
})

describe('v1 « Limites »: only the last block, at the end of the answer, is taken out', () => {
  test('the final « ## Limites » block becomes the limits, one per paragraph', () => {
    const report = reportOf(v1Result(`${SYNTHESIS}\n\n${CODE_LIMITS}`))
    assert.deepEqual(report.limits, ['Code NAF non officiel.', 'Données fictives : interne.'])
    assert.equal(report.synthesis, SYNTHESIS)
    assert.doesNotMatch(report.synthesis, /Limites/)
  })

  test('no « ## Limites »: the synthesis is the whole answer, no limit', () => {
    const report = reportOf(v1Result(SYNTHESIS))
    assert.equal(report.synthesis, SYNTHESIS)
    assert.deepEqual(report.limits, [])
  })

  test('a « ## Limites » title of the model higher up stays in the synthesis, the final block is taken', () => {
    const model = "## Ce qui va mal\n\nLa trésorerie est faible.\n\n## Limites\n\nLe modèle n'a pas lu l'annexe.\n\n"
      + "## Quoi faire\n\nRelancer les factures."
    const report = reportOf(v1Result(`${model}\n\n${CODE_LIMITS}`))
    assert.equal(report.synthesis, model)
    assert.match(report.synthesis, /## Limites\n\nLe modèle n'a pas lu l'annexe\./)
    assert.match(report.synthesis, /## Quoi faire\n\nRelancer les factures\./)
    assert.deepEqual(report.limits, ['Code NAF non officiel.', 'Données fictives : interne.'])
  })

  test('a « ## Limites » followed by another section is not at the end: nothing is taken out', () => {
    const answer = "## Limites\n\nLe modèle n'a pas lu l'annexe.\n\n## Quoi faire\n\nRelancer les factures."
    const report = reportOf(v1Result(answer))
    assert.equal(report.synthesis, answer)
    assert.deepEqual(report.limits, [])
  })

  test('nothing disappears: every line of the answer is in the synthesis or in the limits', () => {
    const answer = `## Limites\n\nPhrase du modèle.\n\n${SYNTHESIS}\n\n${CODE_LIMITS}`
    const report = reportOf(v1Result(answer))
    const kept = `${report.synthesis}\n${report.limits.join('\n')}`
    for (const line of answer.split('\n').filter((l) => l.trim() && l !== '## Limites')) {
      assert.ok(kept.includes(line), `ligne perdue : ${line}`)
    }
    assert.match(report.synthesis, /Phrase du modèle\./)
  })

  test('Windows line endings', () => {
    const answer = `${SYNTHESIS}\n\n${CODE_LIMITS}`.replace(/\n/g, '\r\n')
    const report = reportOf(v1Result(answer))
    assert.deepEqual(report.limits, ['Code NAF non officiel.', 'Données fictives : interne.'])
    assert.doesNotMatch(report.synthesis, /Limites/)
  })

  test('list items of an older saved analysis lose their dash', () => {
    const report = reportOf(v1Result(`${SYNTHESIS}\n\n## Limites\n\n- Première limite.\n- Seconde limite.`))
    assert.deepEqual(report.limits, ['Première limite.', 'Seconde limite.'])
  })

  test('a title that only starts like « Limites » is not the block of the code', () => {
    const answer = `${SYNTHESIS}\n\n## Limites du modèle\n\nTexte.`
    const report = reportOf(v1Result(answer))
    assert.equal(report.synthesis, answer)
    assert.deepEqual(report.limits, [])
  })
})

// --- v2 (the fixture) -------------------------------------------------------------------------

describe('v2 result: jarvis_tests/fixtures/analysis_v2.json', () => {
  const fixture = readFixtureV2() as {
    answer: string
    limits: { code: string; text: string }[]
    findings: { id: string; formula_latex: string | null }[]
  }

  test('is recognised as v2', () => {
    assert.equal(reportOf(fixture).version, 2)
  })

  test('findings grouped by kind, in recording order', () => {
    const report = reportOf(fixture)
    assert.deepEqual(ids(report, 'bad'), ['F1', 'F2', 'F4', 'F5', 'F6', 'F7', 'F8'])
    assert.deepEqual(ids(report, 'good'), ['F3'])
    assert.deepEqual(ids(report, 'action'), ['F9', 'F10'])
  })

  test('structured value, LaTeX formula, typed sources, fictitious flag', () => {
    const report = reportOf(fixture)
    const f5 = report.findings.bad.find((f) => f.id === 'F5')!
    assert.deepEqual(f5.figure, { kind: 'value', number: 79.06, unit: 'days' })
    assert.equal(f5.formula, fixture.findings.find((f) => f.id === 'F5')!.formula_latex)
    assert.equal(f5.sources.length, 2)
    assert.equal(f5.sources[0].type, 'balance_sheet')
    assert.equal(f5.agent, 'bilan')

    const fictitious = report.findings.bad.filter((f) => f.fictitious).map((f) => f.id)
    assert.deepEqual(fictitious, ['F7', 'F8'])

    const f9 = report.findings.action.find((f) => f.id === 'F9')!
    assert.equal(f9.figure, null)
    assert.equal(f9.formula, null)
    assert.deepEqual(f9.sources.map((s) => s.type), ['finding', 'finding'])
    assert.deepEqual(report.findings.action.find((f) => f.id === 'F10')!.sources.map((s) => s.type), ['none'])
  })

  test('limits: the texts of the code, in their order', () => {
    assert.deepEqual(reportOf(fixture).limits, fixture.limits.map((l) => l.text))
  })

  // DAT-13: the paper for the bank leaves the internal findings out, and this sentence with them
  test('the limit about the invented internal data is known, in v2 by its code, in v1 by its words', () => {
    const sentence = fixture.limits.find((l) => l.code === 'fictitious_data')!.text
    assert.equal(reportOf(fixture).fictitiousLimit, sentence)
    assert.equal(reportOf({ ...fixture, limits: [] }).fictitiousLimit, null)
    assert.equal(reportOf(v1Result(`${SYNTHESIS}\n\n${CODE_LIMITS}`)).fictitiousLimit, 'Données fictives : interne.')
    assert.equal(reportOf(v1Result(SYNTHESIS)).fictitiousLimit, null)
  })

  test('synthesis: the answer as is', () => {
    assert.equal(reportOf(fixture).synthesis, fixture.answer)
  })

  test('pending actions in the shape of the decision bar, statuses in French', () => {
    const report = reportOf(fixture)
    assert.deepEqual(report.pending, [
      { index: 0, agent: 'synthese', tool: 'exporter_rapport', arguments: '{"format": "markdown"}', status: 'en attente' },
    ])
    assert.equal(report.reportAvailable, false)
    assert.equal(report.canSave, true)
    assert.deepEqual(report.documents, [{ name: 'bilan.pdf', pages: 2 }])
    assert.deepEqual(report.fictitiousAgents, ['interne'])
  })

  test('approved and rejected statuses', () => {
    const raw = structuredClone(fixture) as unknown as { pending_actions: { status: string }[] }
    raw.pending_actions = [
      { ...raw.pending_actions[0], status: 'approved' },
      { ...raw.pending_actions[0], status: 'rejected' },
    ]
    assert.deepEqual(reportOf(raw).pending.map((a) => a.status), ['approuvée', 'rejetée'])
  })

  test('a « ## Limites » inside a v2 answer is never taken out: v2 limits come from `limits`', () => {
    const raw = { ...structuredClone(fixture), answer: `${fixture.answer}\n\n## Limites\n\nTexte du modèle.` }
    const report = reportOf(raw)
    assert.equal(report.synthesis, raw.answer)
    assert.deepEqual(report.limits, fixture.limits.map((l) => l.text))
  })

  test('no finding: three empty lists, no refusal', () => {
    const report = reportOf({ ...structuredClone(fixture), findings: [] })
    assert.deepEqual(report.findings, { bad: [], good: [], action: [] })
  })
})

// --- what is neither ---------------------------------------------------------------------------

describe('unknown format: refused with a code, never a crash', () => {
  const fixture = readFixtureV2() as Record<string, unknown>
  const cases: [string, unknown][] = [
    ['null', null],
    ['a string', 'résultat'],
    ['an empty object', {}],
    ['another contract version', { ...fixture, contract_version: '3.0.0' }],
    ['v2 without findings', { ...fixture, findings: undefined }],
    ['v2 without limits', { ...fixture, limits: undefined }],
    ['v1 without groups', { ...v1Result(SYNTHESIS), groups: undefined }],
    ['v1 without answer', { ...v1Result(SYNTHESIS), answer: undefined }],
  ]
  for (const [name, raw] of cases) {
    test(name, () => {
      assert.deepEqual(toReport(raw), { ok: false, code: 'unknown_format' })
    })
  }
})
