// UX-10: every indicator of the DAT-04 registry (backend/indicators/registry.py) has, in French and
// in English, three texts in the dictionary (`t.indicators[indicator_id]`):
// - `label` and `explanation`, shown on the card: everyday words, no glossary term, no judgment;
// - `detail`, shown in the UX-03 panel: the accounting terms and the TTC / HT precision belong here.
// The registry is read as text (like the v2 fixture, tests/paths.ts): adding an indicator to it
// without its texts fails `npm test`. jarvis_tests/test_indicator_ids_readable.py checks that this
// reading finds exactly the ids of REGISTRY. Written before the implementation (D13).

import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { findGlossaryTerms } from '../../src/report/glossary.ts'
import { FRONTEND } from '../paths.ts'

const REGISTRY_FILE = join(FRONTEND, '..', 'backend', 'indicators', 'registry.py')
const LANGS: Lang[] = ['fr', 'en']

function registryIds(): string[] {
  const source = readFileSync(REGISTRY_FILE, 'utf-8')
  return Array.from(source.matchAll(/indicator_id="([^"]+)"/g), (match) => match[1])
}

const IDS = registryIds()

interface Texts {
  label: string
  explanation: string
  detail: string
}

function textsOf(lang: Lang): Record<string, Texts> {
  return DICTIONARIES[lang].indicators as Record<string, Texts>
}

function entry(lang: Lang, indicatorId: string): Texts {
  const found = textsOf(lang)[indicatorId]
  assert.ok(found, `${lang} : aucun texte pour ${indicatorId}`)
  return found
}

const RECEIVABLES = 'efficiency.receivables_days'
const PAYABLES = 'efficiency.payables_days'
const CURRENT_RATIO = 'liquidity.current_ratio'
const QUICK_RATIO = 'liquidity.quick_ratio'

describe('the registry is read', () => {
  test('the registry gives its twelve ids, without duplicate', () => {
    assert.equal(IDS.length, 12)
    assert.equal(new Set(IDS).size, IDS.length)
  })
})

describe('every registry indicator has its texts, in French and in English', () => {
  for (const lang of LANGS) {
    test(`${lang}: exactly the ids of the registry, no more, no less`, () => {
      assert.deepEqual(Object.keys(textsOf(lang)).sort(), [...IDS].sort())
    })

    test(`${lang}: label, explanation and detail are non-empty texts`, () => {
      for (const indicatorId of IDS) {
        const texts = entry(lang, indicatorId)
        for (const field of ['label', 'explanation', 'detail'] as const) {
          assert.equal(typeof texts[field], 'string', `${lang} ${indicatorId}.${field}`)
          assert.ok(texts[field].trim().length > 0, `${lang} ${indicatorId}.${field} vide`)
        }
      }
    })
  }
})

describe('the card stays short and plain', () => {
  for (const lang of LANGS) {
    test(`${lang}: no glossary term in a label or an explanation`, () => {
      const found: string[] = []
      for (const indicatorId of IDS) {
        const { label, explanation } = entry(lang, indicatorId)
        for (const [field, text] of [['label', label], ['explanation', explanation]] as const) {
          for (const match of findGlossaryTerms(text, lang)) found.push(`${indicatorId}.${field} : « ${match.text} »`)
        }
      }
      assert.deepEqual(found, [])
    })

    test(`${lang}: a label fits on one line (70 characters at most)`, () => {
      for (const indicatorId of IDS) {
        const { label } = entry(lang, indicatorId)
        assert.ok(label.length <= 70, `${lang} ${indicatorId} : ${label.length} caractères`)
      }
    })

    test(`${lang}: an explanation is one sentence`, () => {
      for (const indicatorId of IDS) {
        const { explanation } = entry(lang, indicatorId)
        // One final full stop, none inside (decimal commas and points of numbers are not full stops)
        assert.match(explanation, /\.$/, `${lang} ${indicatorId} : pas de point final`)
        assert.doesNotMatch(explanation.slice(0, -1), /[.!?](\s|$)/, `${lang} ${indicatorId} : plus d'une phrase`)
      }
    })
  }
})

describe('no threshold and no judgment that the code does not give', () => {
  // Letter-aware boundaries (`\b` of JavaScript does not see « é » as a letter)
  const words = (list: string) => new RegExp(`(?<!\\p{L})(${list})(?!\\p{L})`, 'iu')
  const JUDGMENT: Record<Lang, RegExp> = {
    fr: words('seuils?|bons?|bonnes?|mauvais|mauvaises?|sains?|saines?|risques?|risquée?s?|inquiétante?s?|idéale?s?'
      + '|normale?s?|excellente?s?|faibles?|élevée?s?|en dessous de|au-dessus de|au moins|au plus'),
    en: words('thresholds?|good|bad|healthy|risks?|risky|worrying|ideal|normal|excellent|weak|high|low|below|above'
      + '|at least|at most'),
  }
  for (const lang of LANGS) {
    test(`${lang}: no judgment word in a label, an explanation or a detail`, () => {
      const found: string[] = []
      for (const indicatorId of IDS) {
        for (const [field, text] of Object.entries(entry(lang, indicatorId))) {
          const match = JUDGMENT[lang].exec(text)
          if (match) found.push(`${indicatorId}.${field} : « ${match[0]} »`)
        }
      }
      assert.deepEqual(found, [])
    })
  }
})

describe('receivables and payables: never a payment delay, TTC / HT in the panel', () => {
  const NOT_A_DELAY: Record<Lang, string> = { fr: 'pas le délai réel de paiement', en: 'not the actual payment time' }
  const VAT: Record<Lang, [RegExp, RegExp]> = {
    fr: [/\bTTC\b/, /\bHT\b/],
    en: [/including VAT/i, /excluding VAT/i],
  }

  for (const lang of LANGS) {
    test(`${lang}: the card says it is not the actual payment delay`, () => {
      for (const indicatorId of [RECEIVABLES, PAYABLES]) {
        assert.ok(entry(lang, indicatorId).explanation.includes(NOT_A_DELAY[lang]), `${lang} ${indicatorId}`)
      }
    })

    test(`${lang}: the receivables card says it is a total of all customers on a single date`, () => {
      const total = lang === 'fr' ? 'total de tous les clients à une seule date' : 'total of all customers on a single date'
      assert.ok(entry(lang, RECEIVABLES).explanation.includes(total))
    })

    test(`${lang}: the detail compares amounts with and without VAT`, () => {
      for (const indicatorId of [RECEIVABLES, PAYABLES]) {
        const { detail } = entry(lang, indicatorId)
        for (const pattern of VAT[lang]) assert.match(detail, pattern, `${lang} ${indicatorId}`)
      }
    })
  }
})

// Read in backend/indicators/registry.py: the fields each formula really uses. The detail names
// each of them, in the words of the registry assumptions and formulas.
const INPUTS: Record<Lang, Record<string, string[]>> = {
  fr: {
    'growth.revenue_yoy_pct': ['chiffre d\'affaires'],
    'profitability.gross_margin_pct': ['chiffre d\'affaires', 'achats consommés'],
    'profitability.operating_margin_pct': ['résultat d\'exploitation', 'chiffre d\'affaires'],
    'profitability.net_margin_pct': ['résultat net', 'chiffre d\'affaires'],
    'liquidity.current_ratio': ['actif circulant', 'découverts', 'dettes fournisseurs', 'dettes fiscales et sociales',
      'autres dettes'],
    'liquidity.quick_ratio': ['actif circulant', 'stocks', 'découverts', 'dettes fournisseurs',
      'dettes fiscales et sociales', 'autres dettes'],
    'liquidity.working_capital': ['capitaux propres', 'emprunts bancaires', 'actif immobilisé'],
    'solvency.financial_debt_to_equity': ['emprunts bancaires', 'découverts', 'capitaux propres'],
    'solvency.equity_ratio_pct': ['capitaux propres', 'total de l\'actif'],
    'efficiency.receivables_days': ['créances clients', 'chiffre d\'affaires'],
    'efficiency.payables_days': ['dettes fournisseurs', 'achats consommés', 'charges externes'],
    'efficiency.inventory_days': ['stocks', 'achats consommés'],
  },
  en: {
    'growth.revenue_yoy_pct': ['revenue'],
    'profitability.gross_margin_pct': ['revenue', 'goods consumed'],
    'profitability.operating_margin_pct': ['operating income', 'revenue'],
    'profitability.net_margin_pct': ['net income', 'revenue'],
    'liquidity.current_ratio': ['current assets', 'overdrafts', 'trade payables', 'tax and social security liabilities',
      'other liabilities'],
    'liquidity.quick_ratio': ['current assets', 'inventory', 'overdrafts', 'trade payables',
      'tax and social security liabilities', 'other liabilities'],
    'liquidity.working_capital': ['equity', 'bank loans', 'fixed assets'],
    'solvency.financial_debt_to_equity': ['bank loans', 'overdrafts', 'equity'],
    'solvency.equity_ratio_pct': ['equity', 'total assets'],
    'efficiency.receivables_days': ['trade receivables', 'revenue'],
    'efficiency.payables_days': ['trade payables', 'goods consumed', 'external charges'],
    'efficiency.inventory_days': ['inventory', 'goods consumed'],
  },
}

// What does not enter the calculation of the two liquidity ratios, and must not be named there
const NOT_IN_FORMULA: Record<Lang, Record<string, RegExp>> = {
  fr: {
    [CURRENT_RATIO]: /stock|créance|trésorerie|disponibilités|emprunt/i,
    [QUICK_RATIO]: /créance|trésorerie|disponibilités|emprunt/i,
  },
  en: {
    [CURRENT_RATIO]: /inventor|stock|receivable|cash|loan/i,
    [QUICK_RATIO]: /receivable|cash|loan/i,
  },
}

const sameApostrophe = (text: string) => text.replace(/’/g, '\'').toLowerCase()

describe('the texts name only what enters the calculation', () => {
  for (const lang of LANGS) {
    test(`${lang}: the map of the inputs covers the registry`, () => {
      assert.deepEqual(Object.keys(INPUTS[lang]).sort(), [...IDS].sort())
    })

    test(`${lang}: the detail names every field of the formula`, () => {
      const missing: string[] = []
      for (const indicatorId of IDS) {
        const detail = sameApostrophe(entry(lang, indicatorId).detail)
        for (const input of INPUTS[lang][indicatorId] ?? []) {
          if (!detail.includes(sameApostrophe(input))) missing.push(`${indicatorId} : ${input}`)
        }
      }
      assert.deepEqual(missing, [])
    })

    test(`${lang}: the liquidity ratios name nothing outside their formula`, () => {
      for (const [indicatorId, forbidden] of Object.entries(NOT_IN_FORMULA[lang])) {
        for (const [field, text] of Object.entries(entry(lang, indicatorId))) {
          assert.doesNotMatch(text, forbidden, `${lang} ${indicatorId}.${field}`)
        }
      }
    })
  }
})
