// POST /api/voice/speak: a text -> a sound in base64. `stub`: fixed sound of the development mode.

import { post } from '../api'

export interface Speech {
  audio: string
  format: string
  mime_type: string
  voice: string
  duration_ms: number
  timings: Array<{ text: string; start_ms: number; end_ms: number }>
  stub: boolean
}

export const speak = (text: string): Promise<Speech> =>
  post<Speech>('/api/voice/speak', { 'Content-Type': 'application/json' }, JSON.stringify({ text }))
