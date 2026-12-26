// The development flag of UX-01: show the v2 fixture without the backend. Pure module
// (tests/unit/fixture-flag.test.ts); the loading itself is in fixture.ts, behind import.meta.env.DEV.

import type { ResultV2, View } from '../types.ts'

// Both are required: a development build AND « ?fixture=v2 » in the address
export function fixtureRequested(search: string, isDev: boolean): boolean {
  if (!isDev) return false
  return new URLSearchParams(search).get('fixture') === 'v2'
}

// The fixture is a v2 `result` alone: wrapped in a finished View, as the API would send it
export function fixtureView(raw: unknown): View {
  if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) {
    throw new Error('fixture v2 invalide : ce n’est pas un objet')
  }
  const result = raw as Partial<ResultV2>
  if (result.contract_version !== '2.0.0' || !Array.isArray(result.findings)) {
    throw new Error('fixture v2 invalide : contract_version 2.0.0 et findings attendus')
  }
  const first = Array.isArray(result.documents) ? result.documents[0] : undefined
  return {
    status: 'terminee',
    elapsed_s: 0,
    document: first ? { name: first.name } : null,
    progress: [],
    result: raw as ResultV2,
  }
}
