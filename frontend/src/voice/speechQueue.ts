// An answer said while it is still being written (VOI-06): its sentences one after the other, the next one asked while the
// previous one speaks. It can be held and go on, when what was heard over it was only a noise.

import type { Voice, VoiceEvents } from './conversation'
import { playerOf, problemOf, refusalOf, silence } from './player'
import { speak } from './speak'
import type { Speech } from './speak'

const ASKED_AHEAD = 2
const BACK_S = 0.4   // held in the middle of a word: it goes on a little before

export class SpeechQueue implements Voice {
  speaking = false
  private readonly events: VoiceEvents
  private readonly sentences: Array<{ text: string; sound: Promise<Speech> | null }> = []
  private written = ''   // what it has said: as in the answer, and as it was pronounced (« BFR », « 1 588 800 € »)
  private spoken = ''
  private at = 0
  private player: HTMLAudioElement | null = null
  private running = false
  private whole = false
  private held = false
  private stopped = false
  private play: () => void = () => {}   // starts the sound that waits, or that was held

  constructor(events: VoiceEvents) {
    this.events = events
  }

  get said(): string {
    return `${this.written}\n${this.spoken}`
  }

  add(text: string) {
    if (this.stopped) return
    this.sentences.push({ text, sound: null })
    this.prepare()
    void this.run()
  }

  close() {
    this.whole = true
    void this.run()
  }

  pause() {
    this.held = true
    this.speaking = false
    this.player?.pause()
  }

  resume() {
    if (!this.held || this.stopped) return
    this.held = false
    if (this.player) this.player.currentTime = Math.max(this.player.currentTime - BACK_S, 0)
    this.play()
  }

  stop() {
    this.stopped = true
    this.speaking = false
    if (this.player) silence(this.player)
  }

  private prepare() {
    for (const sentence of this.sentences.slice(this.at, this.at + ASKED_AHEAD)) {
      if (sentence.sound) continue
      sentence.sound = speak(sentence.text)
      sentence.sound.catch(() => {})   // reported when its turn comes
    }
  }

  // A stopped queue is left where it is: its player is silent and nobody waits for it any more
  private async run() {
    if (this.running || this.stopped) return
    this.running = true
    try {
      for (; this.at < this.sentences.length; this.at += 1) {
        this.prepare()
        const { text, sound } = this.sentences[this.at]
        const speech = await sound
        if (this.stopped || !speech) return
        await this.sayAll(speech, text)
        if (this.stopped) return
      }
    } catch (error) {
      if (this.stopped) return
      this.stop()
      return this.events.onProblem(problemOf(error))
    }
    this.running = false
    if (this.whole) this.events.onEnd()
  }

  private async sayAll(speech: Speech, text: string) {
    const player = playerOf(speech)
    this.player = player
    this.written += ` ${text}`
    for (const { text: words } of speech.timings) this.spoken += ` ${words}`
    await new Promise<void>((resolve, reject) => {
      player.onended = () => resolve()
      player.onerror = () => reject(new Error('sound'))
      this.play = () => {
        player.play().then(() => {
          if (this.stopped) return
          if (this.held) return player.pause()
          this.speaking = true
          this.events.onSound(speech.stub)
        }, (error: unknown) => {
          if (!this.held && !this.stopped) reject(refusalOf(error))   // held before the first sound: not a failure
        })
      }
      if (!this.held) this.play()
    })
    this.play = () => {}
    this.player = null
    this.speaking = false
  }
}
