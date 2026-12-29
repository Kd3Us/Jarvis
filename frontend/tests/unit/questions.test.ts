// UX-07: the suggested questions come from the findings, by rules (no model call). Two analyses give two sets of
// questions, and a question never speaks of something the analysis does not say. Written before the implementation (D13).

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import { EN_INDICATORS, FR_INDICATORS } from '../../src/i18n/indicators.ts'
import type { IndicatorId } from '../../src/i18n/indicators.ts'
import { toReport } from '../../src/report/model.ts'
import { MAX_QUESTIONS, questionText, suggestedQuestions } from '../../src/report/questions.ts'
import type { FindingV2, ResultV2 } from '../../src/types.ts'
import { readFixtureV2 } from '../paths.ts'

const fixture = () => readFixtureV2() as ResultV2
const norm = (text: string) => text.replace(/[\u00a0\u202f]/g, ' ')

let count = 0
function finding(kind: FindingV2['kind'], indicator: string | null, number: number | null, unit = 'percent',
  extra: Partial<FindingV2> = {}): FindingV2 {
  count += 1
  return {
    id: `Q${count}`, agent: 'bilan', kind, origin: indicator ? 'computed' : 'ai', text: `Constat ${count}.`,
    indicator_id: indicator, value: number === null ? null : { number, unit }, formula_latex: null, inputs: [],
    assumptions: [], sources: [], fictitious: false, ...extra,
  } as FindingV2
}
const GROWTH = 'growth.revenue_yoy_pct', GROSS = 'profitability.gross_margin_pct', NET = 'profitability.net_margin_pct'
const CURRENT = 'liquidity.current_ratio', CUSTOMERS = 'efficiency.receivables_days', STOCKS = 'efficiency.inventory_days'
const sector = (kind: FindingV2['kind']) => finding(kind, null, null, 'percent', { agent: 'benchmark' })
const action = () => finding('action', null, null, 'percent', { agent: 'synthese' })

function questions(findings: FindingV2[], limits: string[] = [], lang: 'fr' | 'en' = 'fr'): string[] {
  const outcome = toReport({ ...fixture(), findings, limits: limits.map((text) => ({ code: 'incomplete', text })) })
  assert.ok(outcome.ok)
  return suggestedQuestions(outcome.report).map((question) => norm(questionText(question, DICTIONARIES[lang], lang)))
}

describe('the questions of an analysis', () => {
  test('the demo company: its story first, then where the money waits, then its sector', () => {
    assert.deepEqual(questions([finding('good', GROWTH, 20), finding('bad', GROSS, 20), finding('bad', NET, 0.44),
      finding('bad', CURRENT, 1.26, 'ratio'), finding('bad', CUSTOMERS, 80.54, 'days'), sector('bad'), action()]), [
      'Mes ventes augmentent de 20 %, mais ma marge va mal : pourquoi ?',
      'Mes clients me doivent 80,54 jours de ventes : combien d’argent est bloqué, et que faire ?',
      'Pourquoi mon entreprise fait-elle moins bien que son secteur ?',
    ])
  })

  test('another company gets other questions', () => {
    const first = questions([finding('good', GROWTH, 20), finding('bad', NET, 0.44), finding('bad', CUSTOMERS, 80.54, 'days')])
    const second = questions([finding('bad', GROWTH, -8), finding('good', NET, 6), finding('bad', STOCKS, 95, 'days')])
    const third = questions([finding('good', GROWTH, 4), finding('good', NET, 6), sector('good'), action(), action()])
    const all = [first, second, third]
    for (const one of all) {
      const others = all.filter((other) => other !== one).flat()
      assert.deepEqual(one.slice(0, 2).filter((text) => others.includes(text)), [])
    }
    assert.deepEqual(second.slice(0, 2), [
      'J’ai 95 jours d’achats en stock : est-ce trop ?', 'Mes ventes évoluent de -8 % sur un an : qu’est-ce que cela change ?'])
    assert.deepEqual(third, ['Sur quoi mon entreprise fait-elle mieux que son secteur ?',
      'Par quelle action commencer, et pourquoi ?', 'Quel est mon principal point fort, et d’où vient son chiffre ?'])
  })

  test('the same indicators with other figures: the figure of this analysis is in the question', () => {
    assert.match(questions([finding('bad', CUSTOMERS, 61, 'days')])[0], /61 jours/)
    assert.match(questions([finding('bad', CUSTOMERS, 95.5, 'days')])[0], /95,5 jours/)
  })

  test('three at most, never twice the same', () => {
    const many = questions([finding('good', GROWTH, 20), ...Object.keys(FR_INDICATORS).filter((id) => id !== GROWTH)
      .flatMap((id) => [finding('bad', id, 2), finding('bad', id, 2)]), sector('bad'), sector('good'), action(), action()])
    assert.equal(many.length, MAX_QUESTIONS)
    assert.equal(MAX_QUESTIONS, 3)
    assert.equal(new Set(many).size, 3)
  })

  test('the example of the contract', () => {
    const outcome = toReport(fixture())
    assert.ok(outcome.ok)
    const texts = suggestedQuestions(outcome.report).map((question) => norm(questionText(question, DICTIONARIES.fr, 'fr')))
    assert.match(texts[0], /19,05 %/)
    assert.match(texts[1], /79,06 jours/)
    assert.equal(texts.length, 3)
  })
})

describe('a question never speaks of what the analysis does not say', () => {
  test('no comparison with the sector, no action: no question about them', () => {
    const texts = questions([finding('bad', CURRENT, 0.8, 'ratio')]).join(' ')
    assert.doesNotMatch(texts, /secteur|action/)
  })

  test('sales up with good margins, or sales down with a bad one: not the story of the demo company', () => {
    assert.doesNotMatch(questions([finding('good', GROWTH, 20), finding('good', NET, 8)]).join(' '), /augmentent/)
    assert.doesNotMatch(questions([finding('bad', GROWTH, -5), finding('bad', NET, 1)]).join(' '), /augmentent/)
  })

  test('nothing about the fictitious internal data', () => {
    const texts = questions([finding('bad', CUSTOMERS, 80, 'days', { fictitious: true, agent: 'interne' }),
      finding('bad', null, null, 'percent', { fictitious: true, text: 'Un client pèse 38 % des ventes.' })]).join(' ')
    assert.doesNotMatch(texts, /80|38/)
    const invented = questions([{ ...sector('bad'), fictitious: true }]).join(' ')
    assert.doesNotMatch(invented, /secteur/)
  })

  test('the figure of the year before is not given as the one of this year', () => {
    const before = finding('bad', CUSTOMERS, 40.75, 'days', { inputs: [{ field: 'balance_sheet.assets.trade_receivables',
      period: 'n_minus_1', value: 670000, source: { type: 'balance_sheet', document: 'bilan.pdf', page: 1, label: 'Clients', fictitious: false } }] } as Partial<FindingV2>)
    assert.doesNotMatch(questions([before]).join(' '), /40,75/)
  })

  test('mixed results against the sector', () => {
    assert.ok(questions([sector('bad'), sector('good')]).includes('Où mon entreprise fait-elle mieux, et moins bien, que son secteur ?'))
  })

  test('one action only: no « first »', () => {
    assert.ok(questions([action()]).includes('Pourquoi l’action proposée est-elle utile ?'))
  })
})

describe('a question is true for the finding it comes from', () => {
  const EQUITY = 'solvency.equity_ratio_pct', OPERATING = 'profitability.operating_margin_pct'

  test('sales that do not rise are not said to rise, wherever the finding was put', () => {
    for (const number of [0, -8]) {   // a stable year is « bon » for the code (finding_rules.py)
      const texts = questions([finding('good', GROWTH, number), finding('bad', GROSS, 20)])
      assert.doesNotMatch(texts.join(' '), /augmentent/)
      assert.match(texts[0], /Il me reste 20 %/)
    }
  })

  test('one margin goes well, another one badly: the bad one is named, not « my margin »', () => {
    const texts = questions([finding('good', GROWTH, 20), finding('good', GROSS, 31), finding('bad', NET, 1.3)])
    assert.equal(texts[0], 'Mon bénéfice final est de 1,3 % des ventes : est-ce inquiétant ?')
  })

  test('a loss is called a loss: nothing « earns » or « funds » a negative figure', () => {
    const fr = questions([finding('bad', OPERATING, -5), finding('bad', NET, -4.2), finding('bad', EQUITY, -12)])
    assert.deepEqual(fr, ['Mon activité courante perd de l’argent (-5 % des ventes) : que faire ?',
      'Mon entreprise perd de l’argent au final (-4,2 % des ventes) : que faire ?',
      'L’argent des propriétaires est passé sous zéro (-12 %) : est-ce grave ?'])
    assert.match(questions([finding('bad', GROSS, -3)])[0], /ne couvrent pas le coût des marchandises \(-3 % des ventes\)/)
    const en = questions([finding('bad', OPERATING, -5), finding('bad', NET, -4.2), finding('bad', EQUITY, -12)], [], 'en')
    assert.doesNotMatch(en.join(' '), /earns|profit|fund/)
  })

  test('an action on the fictitious data is not an action for the company', () => {
    assert.doesNotMatch(questions([{ ...action(), agent: 'interne', fictitious: true }]).join(' '), /action/)
  })
})

describe('an analysis without known indicators', () => {
  // What the API sends when the tables of the balance sheet could not be read
  const one = (texte: string, chiffre: string | null, extra = {}) =>
    ({ texte, source: 'bilan.pdf', source_affichee: 'bilan.pdf', chiffre, formule: null, agent: 'bilan', fictive: false, indicator_id: null, ...extra })
  function v1(problem: string): string[] {
    const { answer, trace, documents } = fixture()
    const outcome = toReport({ answer, trace, documents, pending: [], groups: [
      { type: 'bon', title: 'Bon', findings: [one('Les ventes progressent.', '20 %')] },
      { type: 'mauvais', title: 'Mauvais', findings: [one(problem, '5'), one('Sous la médiane.', null, { agent: 'benchmark' })] },
      { type: 'action', title: 'À faire', findings: [one('Relancer.', null), one('Négocier.', null)] },
    ] })
    assert.ok(outcome.ok && outcome.report.version === 1)
    return suggestedQuestions(outcome.report).map((question) => norm(questionText(question, DICTIONARIES.fr, 'fr')))
  }

  test('two companies whose tables could not be read: each one gets its own problem first', () => {
    const [first, second] = [v1('Le découvert atteint 635 900 €.'), v1('La trésorerie couvre 5 jours de charges.')]
    assert.equal(first[0], 'Explique-moi ce constat : « Le découvert atteint 635 900 €. »')
    assert.notDeepEqual(first, second)
    assert.equal(new Set(first).size, 3)
  })

  test('a loss given as text (v1) is a loss too', () => {
    const { answer, trace, documents } = fixture()
    const outcome = toReport({ answer, trace, documents, pending: [], groups: [
      { type: 'mauvais', title: 'Mauvais', findings: [one('La marge nette est négative.', '-4,20 %', { indicator_id: NET })] }] })
    assert.ok(outcome.ok)
    const [question] = suggestedQuestions(outcome.report)
    assert.match(norm(questionText(question, DICTIONARIES.fr, 'fr')), /perd de l’argent au final \(-4,20 % des ventes\)/)
  })

  test('a v1 result, or a sentence of the model: the finding itself is quoted when it is short', () => {
    const texts = questions([finding('bad', null, null, 'percent', { text: 'Le découvert atteint 635 900 €.' })])
    assert.equal(texts[0], 'Explique-moi ce constat : « Le découvert atteint 635 900 €. »')
    const long = questions([finding('bad', null, null, 'percent', { text: 'x'.repeat(200) })]).join(' ')
    assert.doesNotMatch(long, /xxx/)
  })

  test('no finding at all: what could not be checked, and a summary', () => {
    assert.deepEqual(questions([], ['Le bilan est incomplet.']), ['Qu’est-ce que cette analyse n’a pas pu vérifier ?',
      'Peux-tu résumer cette analyse en trois phrases ?'])
    assert.deepEqual(questions([]), ['Peux-tu résumer cette analyse en trois phrases ?'])
  })
})

describe('both languages', () => {
  test('every indicator has its question, with its figure, in French and in English', () => {
    for (const [lang, indicators] of [['fr', FR_INDICATORS], ['en', EN_INDICATORS]] as const) {
      for (const id of Object.keys(indicators)) {
        const text = DICTIONARIES[lang].questions.indicator[id as IndicatorId]('12 %')
        assert.ok(text.includes('12 %') && text.trimEnd().endsWith('?'), `${lang} ${id}`)
      }
    }
  })

  test('in English', () => {
    const texts = questions([finding('good', GROWTH, 20), finding('bad', NET, 0.44), sector('bad'), action(), action()], [], 'en')
    assert.deepEqual(texts, ['My sales are up 20%, but my margin is in trouble: why?', 'Why does my company do worse than its sector?',
      'Which action should I start with, and why?'])
  })
})
