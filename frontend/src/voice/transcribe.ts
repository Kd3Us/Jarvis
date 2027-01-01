// POST /api/voice/transcribe: the recording as it is, in memory. `stub`: fixed text of the development mode.

import { post } from '../api'

export interface Transcription {
  text: string
  language: string
  duration_ms: number | null
  stub: boolean
}

export const transcribe = (recording: Blob): Promise<Transcription> =>
  post<Transcription>('/api/voice/transcribe', { 'Content-Type': recording.type }, recording)
