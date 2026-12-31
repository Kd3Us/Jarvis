// The loudspeakers, for the answers read on demand (VOI-05) and for the live conversation (VOI-06).

import { ApiError } from '../api'
import type { Speech } from './speak'
import { speechProblem } from './speechParts'
import type { SpeechProblem } from './speechParts'

export class Blocked extends Error {}

export function problemOf(error: unknown): SpeechProblem {
  if (error instanceof ApiError) return speechProblem(error.code)
  return error instanceof Blocked ? 'blocked' : 'failed'
}

export const playerOf = (speech: Speech): HTMLAudioElement => new Audio(`data:audio/wav;base64,${speech.audio}`)

// Why the browser did not play: its rule on sounds that nobody asked for, or the sound itself
export const refusalOf = (error: unknown): Error =>
  error instanceof Error && error.name === 'NotAllowedError' ? new Blocked() : new Error('sound')

// Off for good: without its source, the « play » key of the keyboard cannot start the sound again
export function silence(player: HTMLAudioElement) {
  player.pause()
  player.removeAttribute('src')
  player.load()
}
