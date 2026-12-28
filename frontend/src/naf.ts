// BEN-02: what the nomenclature says of the typed NAF code (GET /api/naf): its label, and the closest activities with the
// reason of each one. The server ranks them (backend/services/naf_neighbours.py); labels and reasons are French texts.

import { ApiError } from './api'

export interface CloseActivity {
  code: string
  label: string
  level: 'class' | 'group' | 'division'
  reason: string
}

export interface NafProfile {
  code: string
  label: string
  compared_class: string   // « 46.39 »: what the Benchmark compares
  close: CloseActivity[]
}

export async function describeNaf(code: string): Promise<NafProfile> {
  let response: Response
  try {
    response = await fetch(`/api/naf?${new URLSearchParams({ code })}`)
  } catch {
    throw new ApiError(0, 'api_down', '')
  }
  const body = await response.json().catch(() => null) as (NafProfile & { error?: { code?: string; message?: string } }) | null
  if (response.ok && body) return body
  if (!body?.error?.message) throw new ApiError(response.status, 'api_down', '')
  throw new ApiError(response.status, body.error.code ?? 'unknown', body.error.message)
}
