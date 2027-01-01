// Calls to the local Echo API (proxied by Vite to 127.0.0.1:8000).
// Every POST sends X-Echo: 1, which the server requires.

import type { PrivacyFacts } from './types'
import type { CompanyProfile } from './company'
import type { Levers, SimulationResult } from './simulation'
import type { ChatReply, ChatState, View } from './types'
import { voiceAnswersOn } from './voice/preference'

export const REPORT_URL = '/api/analysis/report'

// Never shown as is: the screen shows the text of the dictionary for the code « api_down » (errors.ts)
const API_DOWN_MESSAGE = 'The Echo API is not responding.'

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

export async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch {
    throw new ApiError(0, 'api_down', API_DOWN_MESSAGE)
  }
  return readBody<T>(response)
}

// The JSON body, or the error it describes
export async function readBody<T>(response: Response): Promise<T> {
  let body: unknown = null
  try {
    body = await response.json()
  } catch {
    // The Vite proxy answers with plain text when the API is stopped
  }
  if (!response.ok) {
    const error = (body as { error?: { code?: string; message?: string } } | null)?.error
    if (!error?.message) throw new ApiError(response.status, 'api_down', API_DOWN_MESSAGE)
    throw new ApiError(response.status, error.code ?? 'unknown', error.message)
  }
  return body as T
}

export function post<T>(path: string, headers: Record<string, string> = {}, body?: BodyInit): Promise<T> {
  return call<T>(path, { method: 'POST', headers: { 'X-Echo': '1', ...headers }, body })
}

// INT-01: every call that returns a View asks for the v2 contract. The API answers in v1 when a result
// has no figure computed by the code (docs/API_CONTRACT.md); report/model.ts reads both.
const V2 = '?contract=2'

export const getView = (): Promise<View> => call<View>(`/api/analysis${V2}`)

export const getPrivacy = (): Promise<PrivacyFacts> => call<PrivacyFacts>('/api/privacy')

// companyHeaders (BEN-01): X-Echo-Siren and X-Echo-Naf typed on the upload screen (company.ts)
export const startAnalysis = (file: File, companyHeaders: Record<string, string> = {}): Promise<View> =>
  post<View>(
    `/api/analysis${V2}`,
    { 'Content-Type': 'application/pdf', 'X-Echo-Filename': encodeURIComponent(file.name), ...companyHeaders },
    file,
  )

// BEN-01: profile of a SIREN / SIRET (codes and INSEE labels, never a name); the id goes in the
// body, never in the URL, so no access log keeps it
export const lookupCompany = (id: string): Promise<{ company: CompanyProfile }> =>
  post<{ company: CompanyProfile }>('/api/company', { 'Content-Type': 'application/json' }, JSON.stringify({ id }))

// UX-06: one button for the two kinds of file, a project (UX-05) and an older saved analysis. Another JSON goes to the second
// address, which refuses it; what is not JSON stays here (errors.ts), because the server would answer with the words of a program
export const loadSaved = async (file: File): Promise<View> => {
  const text = await file.text()
  let content: { format?: unknown } | null
  try {
    content = JSON.parse(text)
  } catch {
    throw new ApiError(0, 'not_a_saved_file', 'Not a JSON file.')
  }
  return post<View>(`${content?.format === 'echo-project' ? '/api/project/import' : '/api/analysis/saved'}${V2}`,
    { 'Content-Type': 'application/json' }, text)
}

// The balance sheet, the analysis and the conversation in one file. Read whole before it is given to the browser: a link would
// download the error of the server
export async function exportProject(): Promise<Blob> {
  let response: Response
  try {
    response = await fetch('/api/project/export')
    if (response.ok) return await response.blob()
  } catch {
    throw new ApiError(0, 'api_down', API_DOWN_MESSAGE)
  }
  return readBody<never>(response)   // always throws: the error it describes
}

export const decide = (index: number, decision: 'approve' | 'reject'): Promise<View> =>
  post<View>(`/api/analysis/pending/${index}/${decision}${V2}`)

// UX-09: the margins with other prices, quantities or costs; computed by the server, nothing is kept
export const simulate = (levers: Levers): Promise<SimulationResult> =>
  post<SimulationResult>('/api/simulate', { 'Content-Type': 'application/json' }, JSON.stringify(levers))

// --- chat about the finished analysis ---

export const getChat = (): Promise<ChatState> => call<ChatState>('/api/analysis/chat')

// `spoken` (CTR-04): the user listens to the answers, so they should be short
export const askChat = (question: string): Promise<ChatReply> =>
  post<ChatReply>('/api/analysis/chat', { 'Content-Type': 'application/json' },
    JSON.stringify({ question, spoken: voiceAnswersOn() }))

// The body of a question. `spoken` (CTR-04): the user listens to the answers, so they should be short
export const askingBody = (question: string, spoken = voiceAnswersOn()): string => JSON.stringify({ question, spoken })

export const resetChat = (): Promise<{ messages: [] }> => post<{ messages: [] }>('/api/analysis/chat/reset')
