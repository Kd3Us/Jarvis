// UX-01: what a finding card shows, in French and in English. v1 figures and sources are server
// text, shown as is; v2 values and typed sources are formatted by the screen.

import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { formatFigure, sourceLine } from '../../src/report/format.ts'
import { SRC } from '../paths.ts'

// Intl writes U+202F / U+00A0 for spaces and may write U+2212 for minus: compared as plain text
const plain = (text: string) => text.replace(/[\u202f\u00a0]/g, ' ').replace(/\u2212/g, '-')

describe('formatFigure', () => {
  test('a v1 figure is server text: unchanged in both languages', () => {
    const figure = { kind: 'text' as const, text: '19,05 %' }
    assert.equal(formatFigure(figure, 'fr'), '19,05 %')
    assert.equal(formatFigure(figure, 'en'), '19,05 %')
  })

  const cases: [string, number, string, string][] = [
    ['EUR', 12000, '12 000 €', '€12,000'],
    ['EUR', 244500, '244 500 €', '€244,500'],
    ['percent', 19.05, '19,05 %', '19.05%'],
    ['percent', 38, '38 %', '38%'],
    ['days', 79.06, '79,06 jours', '79.06 days'],
    ['days', 1, '1 jour', '1 day'],
    ['months', 3, '3 mois', '3 months'],
    ['months', 1, '1 mois', '1 month'],
    ['ratio', 1.5, '1,5', '1.5'],
    ['count', 1204, '1 204', '1,204'],
    ['days', -20.34, '-20,34 jours', '-20.34 days'],
  ]
  for (const [unit, number, fr, en] of cases) {
    test(`${number} ${unit}`, () => {
      const figure = { kind: 'value' as const, number, unit }
      assert.equal(plain(formatFigure(figure, 'fr')), fr)
      assert.equal(plain(formatFigure(figure, 'en')), en)
    })
  }

  test('at most two decimals', () => {
    assert.equal(plain(formatFigure({ kind: 'value', number: 1.23456, unit: 'ratio' }, 'fr')), '1,23')
  })

  // UX-13: « 395500 € » in the report printed for the bank. Intl writes U+202F between the thousands, a thin space that
  // none of the fonts of Echo has: the browser took it from another font, where it can hardly be seen
  test('the thousands are separated by a space that the fonts have', () => {
    const figure = { kind: 'value' as const, number: 395500, unit: 'EUR' }
    assert.equal(formatFigure(figure, 'fr'), '395\u00a0500\u00a0€')
    assert.equal(formatFigure({ ...figure, number: 7200000, unit: 'count' }, 'fr'), '7\u00a0200\u00a0000')
    assert.equal(formatFigure({ ...figure, number: 1234.5, unit: 'days' }, 'fr'), '1\u00a0234,5 jours')
    assert.equal(formatFigure(figure, 'en'), '€395,500')
  })

  test('no other file asks Intl for a number on its own', () => {
    const files = (readdirSync(SRC, { recursive: true }) as string[]).filter((name) => /\.tsx?$/.test(name))
    const own = files.filter((name) => readFileSync(join(SRC, name), 'utf8').includes('NumberFormat('))
    assert.deepEqual(own, [join('report', 'format.ts')])
  })

  test('another ISO 4217 currency', () => {
    assert.equal(plain(formatFigure({ kind: 'value', number: 1500, unit: 'USD' }, 'en')), '$1,500')
  })
})

describe('sourceLine', () => {
  test('a v1 source is server text: unchanged', () => {
    const source = { type: 'text' as const, text: 'DONNÉES FICTIVES — crm_clients.csv' }
    assert.equal(sourceLine(source, 'fr'), 'DONNÉES FICTIVES — crm_clients.csv')
    assert.equal(sourceLine(source, 'en'), 'DONNÉES FICTIVES — crm_clients.csv')
  })

  test('balance sheet: document, page and label', () => {
    const source = { type: 'balance_sheet' as const, document: 'bilan.pdf', page: 1, label: 'Créances clients', fictitious: false }
    assert.equal(sourceLine(source, 'fr'), 'bilan.pdf, p. 1 — Créances clients')
    assert.equal(sourceLine(source, 'en'), 'bilan.pdf, p. 1 — Créances clients')
  })

  test('internal file: document and locator', () => {
    const source = { type: 'internal' as const, document: 'crm_clients.csv', locator: 'client_id CL-001, colonne part_ca_n_pct', fictitious: true }
    assert.equal(sourceLine(source, 'fr'), 'crm_clients.csv — client_id CL-001, colonne part_ca_n_pct')
  })

  test('external dataset: provider, dataset, locator, data date and reading date, in the language', () => {
    const source = {
      type: 'external' as const,
      provider: 'data.economie.gouv.fr',
      dataset: 'ratios_inpi_bce_sectors',
      locator: 'classe NAF 4669, exercice 2021',
      data_date: '2021',
      retrieved_at: '2026-12-24',
      fictitious: false,
    }
    assert.equal(sourceLine(source, 'fr'),
      'data.economie.gouv.fr · ratios_inpi_bce_sectors — classe NAF 4669, exercice 2021 (données 2021, lues le 2026-12-24)')
    assert.equal(sourceLine(source, 'en'),
      'data.economie.gouv.fr · ratios_inpi_bce_sectors — classe NAF 4669, exercice 2021 (data 2021, retrieved 2026-12-24)')
  })

  test('another finding', () => {
    const source = { type: 'finding' as const, finding_id: 'F5', fictitious: false }
    assert.equal(sourceLine(source, 'fr'), 'Constat F5')
    assert.equal(sourceLine(source, 'en'), 'Finding F5')
  })

  test('no source: the reason, said explicitly', () => {
    const source = { type: 'none' as const, reason: 'Constat sans chiffre' }
    assert.equal(sourceLine(source, 'fr'), 'Aucune source : Constat sans chiffre')
    assert.equal(sourceLine(source, 'en'), 'No source: Constat sans chiffre')
  })
})
