// Readable errors, in product words. The server messages name the provider or the .env file:
// they stay in the server logs and in the API contract, the screen shows these texts instead.
// The texts are in the dictionary; `fromServer` marks a message passed on as the server wrote it
// (French), so the screen can give it lang="fr".

import type { AnalysisErrorCode, Dictionary } from './i18n/dictionary'

// How the analysis can go on after the error
export type Retry = 'countdown' | 'now' | 'none'

export interface ErrorText {
  title: string
  message: string
  help: string | null
  retry: Retry
  // Offer « Open a saved analysis » (the demo can go on without the service)
  offerSaved: boolean
  fromServer: boolean
}

const ANALYSIS_BEHAVIOUR: Record<AnalysisErrorCode, { retry: Retry; offerSaved: boolean }> = {
  RATE_LIMIT: { retry: 'countdown', offerSaved: true },
  CREDIT_EXHAUSTED: { retry: 'now', offerSaved: true },
  MODEL_ACCESS_DENIED: { retry: 'none', offerSaved: true },
  MODEL_NOT_FOUND: { retry: 'none', offerSaved: true },
  AUTH_INVALID: { retry: 'none', offerSaved: true },
  REQUEST_TOO_LARGE: { retry: 'now', offerSaved: false },
  PROVIDER_TIMEOUT: { retry: 'now', offerSaved: false },
  PROVIDER_UNAVAILABLE: { retry: 'now', offerSaved: false },
}

function isKnownCode(code: string): code is AnalysisErrorCode {
  return Object.hasOwn(ANALYSIS_BEHAVIOUR, code)
}

// DOCUMENT_REFUSE, UNKNOWN and any other code: the server message names no provider
export function analysisError(code: string, serverMessage: string, t: Dictionary): ErrorText {
  if (!isKnownCode(code)) {
    return {
      title: t.errors.stopped,
      message: serverMessage,
      help: null,
      retry: 'none',
      offerSaved: false,
      fromServer: true,
    }
  }
  return { ...t.errors.analysis[code], ...ANALYSIS_BEHAVIOUR[code], fromServer: false }
}

// --- HTTP errors of the API (chat and actions of the page) ---------------------------------

// Code of an error that is not an ApiError (a bug of the page): no server message then
export const UNEXPECTED_CODE = 'unexpected'

// Messages written by the page itself; any other code shows the server message
function ownMessage(code: string, t: Dictionary): string | null {
  if (code === UNEXPECTED_CODE) return t.app.unexpected
  if (code === 'api_down') return t.errors.apiDown
  if (code === 'stream_cut') return t.chat.cut
  // The server message names the .env file and the key: meant for the developer, not the client
  if (code === 'setup_error') return t.errors.setup
  if (code === 'image_refused') return t.image.refused
  if (code === 'not_a_saved_file') return t.errors.notSaved
  // Development fixture missing or invalid (dev/fixture.ts): the detail is in the console
  if (code === 'fixture_invalid') return t.errors.fixtureInvalid
  return null
}

export function pageError(code: string, serverMessage: string, t: Dictionary): {
  message: string
  fromServer: boolean
} {
  const own = ownMessage(code, t)
  return own === null ? { message: serverMessage, fromServer: true } : { message: own, fromServer: false }
}

export function chatError(code: string, serverMessage: string, t: Dictionary): {
  title: string
  message: string
  fromServer: boolean
} {
  if (code === 'rate_limited') {
    return { title: t.errors.chatRateTitle, message: t.errors.chatRateMessage, fromServer: false }
  }
  if (code === 'provider_error') {
    return { title: t.errors.chatTitle, message: t.errors.chatProvider, fromServer: false }
  }
  return { title: t.errors.chatTitle, ...pageError(code, serverMessage, t) }
}
