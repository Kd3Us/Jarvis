// BEN-01: optional company input of the upload screen (SIREN / SIRET and NAF code), pure functions.
// The server checks everything again (api.py); these only avoid useless calls. A Sirene code that is
// not in NAF rev. 2 is shown, never put in the NAF field (BEN-06: the server converts the NAF 2025).

import type { NafConversion } from './naf2025.ts'

export interface CompanyCode {
  code: string | null
  libelle: string | null
}

// POST /api/company (docs/API_CONTRACT.md): codes and INSEE labels, never a name
export interface CompanyProfile {
  siren: string
  code_naf: string | null
  nomenclature: string           // of code_naf: « rév. 2 », « 2025 » or « inconnue »
  naf_transmis: boolean          // the comparison has its class without any choice
  conversion: NafConversion | null
  forme_juridique: CompanyCode
  effectif: CompanyCode & { annee: string | null }
  region: CompanyCode
  active: boolean
  consulte_le: string
}

const SPACES = /[ \u00a0\u202f]/g
const IDENTIFIER = /^(?:[0-9]{9}|[0-9]{14})$/
const NAF_CODE = /^[0-9]{2}\.[0-9]{2}[A-Z]$/

function luhnValid(digits: string): boolean {
  let total = 0
  for (let index = 0; index < digits.length; index += 1) {
    let value = Number(digits[digits.length - 1 - index]) * (index % 2 === 1 ? 2 : 1)
    if (value > 9) value -= 9
    total += value
  }
  return total % 10 === 0
}

// « 356 000 000 » -> « 356000000 »; anything but 9 or 14 digits with a valid key -> null
export function normalizeCompanyId(raw: string): string | null {
  const digits = raw.trim().replace(SPACES, '')
  return IDENTIFIER.test(digits) && luhnValid(digits) ? digits : null
}

// « 46.69c » -> « 46.69C »; any other format -> null
export function cleanNafCode(raw: string): string | null {
  const code = raw.trim().toUpperCase()
  return NAF_CODE.test(code) ? code : null
}

// Headers of POST /api/analysis: only the typed values, cleaned when they are valid. An invalid
// value is sent as typed, so the server refuses it with its readable message.
export function analysisHeaders(siren: string, naf: string): Record<string, string> {
  const headers: Record<string, string> = {}
  if (siren.trim()) headers['X-Echo-Siren'] = normalizeCompanyId(siren) ?? siren.trim()
  if (naf.trim()) headers['X-Echo-Naf'] = cleanNafCode(naf) ?? naf.trim()
  return headers
}

// The code that may fill the NAF field after a lookup: only one the server would give to the Benchmark as it is
export function nafToPrefill(profile: CompanyProfile): string | null {
  return profile.naf_transmis && !profile.conversion ? profile.code_naf : null
}
