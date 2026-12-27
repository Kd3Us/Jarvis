// UX-10: the glossary. src/report/glossary.ts finds the technical terms of a text (pure, no DOM):
// - findGlossaryTerms(text, lang): the terms found, in the order of the text, without overlap,
//   the longest form first at one place, and only the first occurrence of each term;
//   `start` / `end` are UTF-16 indexes of `text` (JavaScript strings);
// - glossarySegments(text, lang): the text cut around these terms, nothing lost nor added.
// The backend writes French: the screen looks for the French forms; the English forms serve the
// interface texts in English (and the check of tests/unit/indicator-texts.test.ts).
// Each term has a name and a definition in both languages (`t.glossary.terms`).
// Written before the implementation (D13).

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { findGlossaryTerms, glossarySegments, GLOSSARY_TERM_IDS } from '../../src/report/glossary.ts'

const LANGS: Lang[] = ['fr', 'en']

const termsFr = (text: string) => findGlossaryTerms(text, 'fr').map((match) => [match.term, match.text])
const termsEn = (text: string) => findGlossaryTerms(text, 'en').map((match) => [match.term, match.text])

describe('every glossary term has a name and a definition, in French and in English', () => {
  for (const lang of LANGS) {
    test(`${lang}: exactly the terms of the glossary`, () => {
      assert.deepEqual(Object.keys(DICTIONARIES[lang].glossary.terms).sort(), [...GLOSSARY_TERM_IDS].sort())
    })

    test(`${lang}: non-empty name and definition`, () => {
      for (const id of GLOSSARY_TERM_IDS) {
        const { term, definition } = DICTIONARIES[lang].glossary.terms[id]
        assert.ok(term.trim().length > 0, `${lang} ${id} : nom vide`)
        assert.ok(definition.trim().length > 0, `${lang} ${id} : définition vide`)
      }
    })
  }

  test('the terms the plan announced are there', () => {
    for (const id of ['revenue', 'financial_year', 'period_n', 'period_n1', 'percentage_point', 'year_end',
      'balance_sheet', 'income_statement', 'current_assets', 'fixed_assets', 'equity', 'cash', 'overdraft',
      'bank_loans', 'receivables', 'payables', 'tax_social', 'consumed_purchases', 'external_charges',
      'operating_income', 'net_income', 'vat', 'ratio', 'aggregate', 'naf', 'siren', 'sector_median']) {
      assert.ok((GLOSSARY_TERM_IDS as readonly string[]).includes(id), id)
    }
  })
})

describe('French forms, as the backend writes them', () => {
  test('a term of a finding sentence', () => {
    assert.deepEqual(termsFr('Les créances clients représentent 79 jours de chiffre d\'affaires, contre 46 en N-1.'),
      [['receivables', 'créances clients'], ['revenue', 'chiffre d\'affaires'], ['period_n1', 'N-1']])
  })

  test('the typographic apostrophe is read like the straight one', () => {
    assert.deepEqual(termsFr('Le chiffre d’affaires progresse.'), [['revenue', 'chiffre d’affaires']])
  })

  test('upper or lower case at the start of a sentence', () => {
    assert.deepEqual(termsFr('Capitaux propres négatifs.'), [['equity', 'Capitaux propres']])
  })

  test('the longest form wins: « dettes fiscales et sociales », « résultat d\'exploitation »', () => {
    assert.deepEqual(termsFr('Dettes fiscales et sociales en hausse.'), [['tax_social', 'Dettes fiscales et sociales']])
    assert.deepEqual(termsFr('Le résultat d\'exploitation et le résultat net.'),
      [['operating_income', 'résultat d\'exploitation'], ['net_income', 'résultat net']])
  })

  test('plural and synonyms: « découverts », « concours bancaires courants », « disponibilités »', () => {
    assert.deepEqual(termsFr('Les découverts augmentent.'), [['overdraft', 'découverts']])
    assert.deepEqual(termsFr('Les concours bancaires courants (découvert) atteignent 244 500 €.'),
      [['overdraft', 'concours bancaires courants']])
    assert.deepEqual(termsFr('Les disponibilités s\'élèvent à 12 000 € à la clôture N.'),
      [['cash', 'disponibilités'], ['year_end', 'clôture'], ['period_n', 'N']])
  })

  test('only the first occurrence of a term', () => {
    assert.deepEqual(termsFr('Les créances clients baissent ; les créances clients restent fortes.'),
      [['receivables', 'créances clients']])
  })

  test('N and N-1: capital letters only, never the « n » of « n\'est »', () => {
    assert.deepEqual(termsFr('Le chiffre d\'affaires progresse de 19,05 % entre N-1 et N.'),
      [['revenue', 'chiffre d\'affaires'], ['period_n1', 'N-1'], ['period_n', 'N']])
    assert.deepEqual(termsFr('La marge n\'est que de 1,34 %.'), [])
    assert.deepEqual(termsFr('Un seul client (Nord) pèse 38 %.'), [])
  })

  test('« points » only after a number, never « point fort » nor « point de vigilance »', () => {
    assert.deepEqual(termsFr('Marge à 12 %, écart -5,36 points : baisse.'), [['percentage_point', 'points']])
    assert.deepEqual(termsFr('Un point fort et un point de vigilance.'), [])
  })

  test('acronyms as whole words: TTC, HT, CA, NAF, SIREN', () => {
    assert.deepEqual(termsFr('Créances TTC rapportées à un CA HT.'),
      [['vat', 'TTC'], ['revenue', 'CA']])
    assert.deepEqual(termsFr('Le format HTML, le CAC 40, la ville de Cahors.'), [])
    assert.deepEqual(termsFr('Code NAF proposé d\'après le SIREN.'), [['naf', 'Code NAF'], ['siren', 'SIREN']])
  })

  test('no term inside a longer word', () => {
    assert.deepEqual(termsFr('Le bilanciste ratiocine sur l\'exercicer.'), [])
  })

  test('accented terms at the edges of the text', () => {
    assert.deepEqual(termsFr('Trésorerie'), [['cash', 'Trésorerie']])
    assert.deepEqual(termsFr('voir la médiane du secteur'), [['sector_median', 'médiane du secteur']])
  })

  test('a text without any term', () => {
    assert.deepEqual(termsFr('Faire relire cette analyse avant toute décision.'), [])
  })

  test('offsets give back the text of the term', () => {
    const text = 'Ratios sectoriels de l’exercice 2021 : actif immobilisé et charges externes.'
    for (const match of findGlossaryTerms(text, 'fr')) assert.equal(text.slice(match.start, match.end), match.text)
  })
})

describe('English forms', () => {
  test('terms of an English text', () => {
    assert.deepEqual(termsEn('Trade receivables over revenue, including VAT.'),
      [['receivables', 'Trade receivables'], ['revenue', 'revenue'], ['vat', 'including VAT']])
  })

  test('French forms are not looked for in English, and the other way round', () => {
    assert.deepEqual(termsEn('créances clients'), [])
    assert.deepEqual(termsFr('trade receivables'), [])
  })
})

describe('segments', () => {
  test('the segments give back the whole text, in order', () => {
    const text = 'Les créances clients représentent 79 jours de chiffre d\'affaires, contre 46 en N-1.'
    const segments = glossarySegments(text, 'fr')
    assert.equal(segments.map((segment) => segment.text).join(''), text)
    assert.deepEqual(segments.filter((segment) => segment.kind === 'term').map((segment) => segment.text),
      ['créances clients', 'chiffre d\'affaires', 'N-1'])
  })

  test('a term segment names its term', () => {
    const [, term] = glossarySegments('Les capitaux propres.', 'fr')
    assert.deepEqual(term, { kind: 'term', text: 'capitaux propres', term: 'equity' })
  })

  test('no term: one text segment; empty text: no segment', () => {
    assert.deepEqual(glossarySegments('Rien à signaler.', 'fr'), [{ kind: 'text', text: 'Rien à signaler.' }])
    assert.deepEqual(glossarySegments('', 'fr'), [])
  })

  test('a character outside the BMP before a term keeps the cut right', () => {
    const text = '📈 Le résultat net progresse.'
    const segments = glossarySegments(text, 'fr')
    assert.equal(segments.map((segment) => segment.text).join(''), text)
    assert.ok(segments.some((segment) => segment.kind === 'term' && segment.text === 'résultat net'))
  })
})
