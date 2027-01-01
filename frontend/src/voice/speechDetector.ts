// Is the user speaking? (VOI-06) Pure: it gets the loudness of each short piece of sound and says when a sentence starts,
// pauses and ends. A voice is what is well above the noise of the room, for long enough: a click is not. The time is the one
// of the sound, not of a clock: a busy page changes nothing.
// All these numbers are a first choice, made on written sounds: to adjust with a real microphone.

export const TIMES = {
  start: 140,   // voice needed to believe that somebody speaks: « stop » holds little more
  pause: 500,   // a silence that is worth asking for the text
  end: 1500,    // a silence that ends the sentence
}

// In decibels, 0 is the loudest sound there is
const QUIETEST = -50            // below: never a voice
const QUIETEST_OVER_ECHO = -44  // what is left of its voice is weaker, once the browser has taken it off
const ABOVE_NOISE = 12          // to start a sentence
const ABOVE_NOISE_OVER_ECHO = 16
const STILL_ABOVE_NOISE = 8     // to go on: the end of a word is weaker than its beginning
const STILL_VOICE_MS = 100

// The noise of the room is the quietest moment of the last three seconds: there is always one between two words
const SLOT_MS = 300
const SLOTS = 10
const FLOOR = -70
// Before it is known: the user may speak as soon as the microphone opens
const EXPECTED = -50
const KNOWN_AFTER_MS = 900

export type SpeechEvent = 'start' | 'pause' | 'end'

export function loudness(samples: Float32Array): number {
  let sum = 0
  for (const sample of samples) sum += sample * sample
  return samples.length > 0 ? Math.sqrt(sum / samples.length) : 0
}

export class SpeechDetector {
  echoing = false   // Echo is speaking in the loudspeakers
  voice = false     // the last piece of sound belongs to a voice
  paused = false    // a silence longer than the holes between two words
  private speaking = false
  private run = 0       // voice of the last moments, in ms: it fades in a hole, so that two short words make a long one
  private silence = 0
  private quietest: number[] = [EXPECTED]
  private slot = 0
  private known = 0

  push(level: number, ms: number): SpeechEvent | null {
    const decibels = 20 * Math.log10(Math.max(level, 1e-6))
    if (level > 0) this.followNoise(decibels, ms)   // zeros: a microphone that wakes up, or that is cut
    const loud = decibels >= this.threshold()
    this.run = loud ? Math.min(this.run + ms, TIMES.start) : Math.max(this.run - ms, 0)
    if (!this.speaking) {
      this.voice = this.run >= TIMES.start
      if (!this.voice) return null
      this.speaking = true
      this.paused = false
      this.silence = 0
      return 'start'
    }
    this.voice = this.run >= STILL_VOICE_MS
    if (this.voice) {
      this.silence = 0
      this.paused = false
      return null
    }
    this.silence += ms
    if (this.silence >= TIMES.end) {
      this.speaking = false
      this.run = 0
      return 'end'
    }
    if (this.paused || this.silence < TIMES.pause) return null
    this.paused = true
    return 'pause'
  }

  // The sentence in progress is forgotten; the noise of the room is not
  reset() {
    this.speaking = false
    this.run = 0
  }

  private threshold(): number {
    const noise = Math.max(Math.min(...this.quietest), FLOOR)
    if (this.speaking) return Math.max(noise + STILL_ABOVE_NOISE, QUIETEST)
    return this.echoing ? Math.max(noise + ABOVE_NOISE_OVER_ECHO, QUIETEST_OVER_ECHO) : Math.max(noise + ABOVE_NOISE, QUIETEST)
  }

  private followNoise(decibels: number, ms: number) {
    if (this.slot >= SLOT_MS) {
      this.quietest.push(decibels)
      if (this.quietest.length > SLOTS) this.quietest.shift()
      this.slot = 0
    }
    if (this.known < KNOWN_AFTER_MS) {
      this.known += ms
      if (this.known >= KNOWN_AFTER_MS) this.quietest[0] = decibels   // the expected noise leaves
    }
    const last = this.quietest.length - 1
    this.quietest[last] = Math.min(this.quietest[last], decibels)
    this.slot += ms
  }
}
