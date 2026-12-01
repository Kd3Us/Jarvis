// Calls to the local Jarvis API (proxied by Vite to 127.0.0.1:8000).
// Every POST sends X-Jarvis: 1, which the server requires.

import type { ChatReply, ChatState, View } from './types'

export const REPORT_URL = '/api/analysis/report'
export const SAVED_FILE_URL = '/api/analysis/saved-file'

const API_DOWN_MESSAGE =
  "L'API Jarvis ne répond pas. Lancez-la avec « python backend/api.py », puis rechargez la page."

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch {
    throw new ApiError(0, 'api_down', API_DOWN_MESSAGE)
  }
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

function post<T>(path: string, headers: Record<string, string> = {}, body?: BodyInit): Promise<T> {
  return call<T>(path, { method: 'POST', headers: { 'X-Jarvis': '1', ...headers }, body })
}

export const getView = (): Promise<View> => call<View>('/api/analysis')

export const startAnalysis = (file: File): Promise<View> =>
  post<View>(
    '/api/analysis',
    { 'Content-Type': 'application/pdf', 'X-Jarvis-Filename': encodeURIComponent(file.name) },
    file,
  )

export const loadExample = (): Promise<View> => post<View>('/api/analysis/example')

export const loadSaved = async (file: File): Promise<View> =>
  post<View>('/api/analysis/saved', { 'Content-Type': 'application/json' }, await file.text())

export const decide = (index: number, decision: 'approve' | 'reject'): Promise<View> =>
  post<View>(`/api/analysis/pending/${index}/${decision}`)

// --- chat about the finished analysis ---

export const getChat = (): Promise<ChatState> => call<ChatState>('/api/analysis/chat')

export const askChat = (question: string): Promise<ChatReply> =>
  post<ChatReply>('/api/analysis/chat', { 'Content-Type': 'application/json' }, JSON.stringify({ question }))

export const resetChat = (): Promise<{ messages: [] }> => post<{ messages: [] }>('/api/analysis/chat/reset')
