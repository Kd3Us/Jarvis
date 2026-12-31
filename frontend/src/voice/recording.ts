// Dictation (VOI-02), pure part: what the browser can record, and what each failure means for the user.
// Contract of the route: docs/API_CONTRACT.md, « POST /api/voice/transcribe ».

import type { Dictionary } from '../i18n/dictionary.ts'

export type DictationProblem = keyof Dictionary['dictation']['problems']

// The API refuses more than 60 s: the recording stops just before
export const MAX_RECORDING_S = 59

// Accepted by the API, best first: Chrome, Edge, Firefox and Safari from 18.4 record WebM, older ones MP4
const TYPES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4']

export function recordingType(isSupported: (type: string) => boolean): string | null {
  return TYPES.find((type) => isSupported(type)) ?? null
}

const BY_ERROR_NAME: Record<string, DictationProblem> = {
  NotAllowedError: 'denied',
  SecurityError: 'denied',
  NotFoundError: 'noMicrophone',
  OverconstrainedError: 'noMicrophone',
  NotReadableError: 'busyMicrophone',
  AbortError: 'busyMicrophone',
  NoLiveSound: 'unsupported',   // voice/microphone.ts
}

export function microphoneProblem(error: unknown): DictationProblem {
  const name = error instanceof Error || error instanceof DOMException ? error.name : ''
  return Object.hasOwn(BY_ERROR_NAME, name) ? BY_ERROR_NAME[name] : 'failed'
}

const BY_CODE: Record<string, DictationProblem> = {
  not_implemented: 'notAvailable',
  setup_error: 'notAvailable',
  audio_too_long: 'tooLong',
  payload_too_large: 'tooLong',
  rate_limited: 'rateLimited',
  timeout: 'timeout',
  api_down: 'apiDown',
}

export function apiProblem(code: string): DictationProblem {
  return Object.hasOwn(BY_CODE, code) ? BY_CODE[code] : 'failed'
}

// The dictated text follows what was typed: it never replaces it
export function joinDraft(draft: string, text: string): string {
  if (draft.trim() === '') return text
  return /\s$/.test(draft) ? draft + text : `${draft} ${text}`
}
