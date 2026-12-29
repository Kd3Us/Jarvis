// BEN-01: minimal company input of the upload screen, pure functions (src/company.ts).
// The server checks everything again; these functions only avoid useless calls and
// never prefill a Sirene code that is not in NAF rev. 2.

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import {
  analysisHeaders,
  cleanNafCode,
  nafToPrefill,
  normalizeCompanyId,
  type CompanyProfile,
} from '../../src/company.ts'

const PROFILE: CompanyProfile = {
  siren: '356000000',
  code_naf: '53.10Z',
  nomenclature: 'rév. 2',
  naf_transmis: true,
  conversion: null,
  forme_juridique: { code: '5510', libelle: "Société anonyme à conseil d'administration" },
  effectif: { code: '53', libelle: '10 000 salariés et plus', annee: '2024' },
  region: { code: '11', libelle: 'Île-de-France' },
  active: true,
  consulte_le: '2026-12-27',
}

describe('normalizeCompanyId', () => {
  test('spaces removed, 9 or 14 digits with a valid Luhn key', () => {
    assert.equal(normalizeCompanyId('356 000 000'), '356000000')
    assert.equal(normalizeCompanyId(' 356\u00a0000\u00a0000 '), '356000000')
    assert.equal(normalizeCompanyId('356 000 000 00048'), '35600000000048')
  })

  test('anything else: null', () => {
    for (const raw of ['', '12345', '999999999', '35600000000049', '356-000-000', '３５６０００００００', '35600000A']) {
      assert.equal(normalizeCompanyId(raw), null, raw)
    }
  })
})

describe('cleanNafCode', () => {
  test('format 00.00A, spaces and case cleaned', () => {
    assert.equal(cleanNafCode('46.69C'), '46.69C')
    assert.equal(cleanNafCode(' 46.69c '), '46.69C')
  })

  test('anything else: null', () => {
    for (const raw of ['', '4669', '46.69', '4669C', '46.69CC', '46-69C']) {
      assert.equal(cleanNafCode(raw), null, raw)
    }
  })
})

describe('analysisHeaders', () => {
  test('nothing typed: no header', () => {
    assert.deepEqual(analysisHeaders('', ''), {})
  })

  test('typed values are sent cleaned', () => {
    assert.deepEqual(analysisHeaders('356 000 000', '46.69c'), { 'X-Echo-Siren': '356000000', 'X-Echo-Naf': '46.69C' })
    assert.deepEqual(analysisHeaders('', '46.69C'), { 'X-Echo-Naf': '46.69C' })
    assert.deepEqual(analysisHeaders('356000000', ''), { 'X-Echo-Siren': '356000000' })
  })
})

describe('nafToPrefill', () => {
  test('a code of the NAF rev. 2 can fill the NAF field', () => {
    assert.equal(nafToPrefill(PROFILE), '53.10Z')
  })

  test('a code of an unknown version is shown, never prefilled', () => {
    assert.equal(nafToPrefill({ ...PROFILE, code_naf: '00.00Z', nomenclature: 'inconnue', naf_transmis: false }), null)
  })

  test('BEN-06: a code of the NAF 2025 is not prefilled, the report says that it comes from Sirene', () => {
    const conversion = { code: '53.10Y', label: 'Activités de poste', compared_class: '53.10', equivalents: [{ code: '53.10Z', label: 'Poste' }] }
    assert.equal(nafToPrefill({ ...PROFILE, code_naf: '53.10Y', nomenclature: '2025', conversion }), null)
  })

  test('no code: nothing to prefill', () => {
    assert.equal(nafToPrefill({ ...PROFILE, code_naf: null, naf_transmis: false }), null)
  })
})
