// A live conversation (VOI-06): the microphone stays open, a sentence is written while it is said and leaves alone after a
// silence, Echo answers aloud from its first sentence, and the user can speak over it.
// Neither React nor the browser here: the microphone, the dictation, the chat and the voice are given (`Parts`), so that every
// case can be tried without a sound.
//
// Echo must not hear itself. The browser takes its voice off the microphone (microphone.ts), a voice has to be louder while it
// speaks (speechDetector.ts), and what is written then is compared to what it was saying (heard.ts). After two false alarms
// without a question between them, it no longer listens while it speaks.

import type { DictationProblem } from './recording.ts'
import { apiProblem, microphoneProblem } from './recording.ts'
import { isInvented, isOwnVoice, isStop } from './heard.ts'
import { loudness, SpeechDetector } from './speechDetector.ts'
import type { SpeechProblem } from './speechParts.ts'
import { completeSentences } from './speechParts.ts'
import { wavOf } from './wav.ts'

export const LONGEST_MS = 30_000     // one question; the API refuses more than 60 s
export const IDLE_MS = 120_000       // the microphone does not stay open on an empty room
const BEFORE_MS = 1000               // kept from before the voice is recognised: its first word can be too short alone
const BEFORE_OVER_ECHO_MS = 500      // less over Echo: its own words are there too
const PREVIEW_MS = 2500              // of new voice, before a long sentence is written again
const ECHO_TAIL_MS = 600             // its last word is still in the room
const FALSE_ALARMS = 2
const WORTH_A_WORD_MS = 500          // a shorter noise that gave no text is not worth a message

export type Phase = 'off' | 'asking' | 'listening' | 'hearing' | 'writing' | 'thinking' | 'speaking'
export type Note = 'notUnderstood' | 'tooLong' | 'deaf' | 'idle'
export type VoiceTrouble = { from: 'dictation'; problem: DictationProblem } | { from: 'voice'; problem: SpeechProblem }

// In ms, to a tenth of a second. What the user waits for, from the last word to the first sound (`total`), is made of `wait` (the
// silence that ends the question), `answer` (from the question to its first complete sentence) and `voice` (the rest).
// `text`: the last dictation, which takes place during the silence
export interface Durations {
  text: number | null
  wait: number
  answer: number
  voice: number
  total: number
}

export interface ConversationView {
  phase: Phase
  heard: string             // the sentence being said, as far as it is written
  interruptible: boolean    // false: Echo does not listen while it speaks
  durations: Durations | null
  note: Note | null
  problem: VoiceTrouble | null
  stub: boolean             // fixed text or fixed sound of the development mode
}

export const OFF: ConversationView = {
  phase: 'off', heard: '', interruptible: true, durations: null, note: null, problem: null, stub: false,
}

export interface Microphone {
  rate: number
  close: () => void
}

export interface VoiceEvents {
  onSound: (stub: boolean) => void              // each time a sentence starts to be heard
  onEnd: () => void                             // everything was said, or cannot be
  onProblem: (problem: SpeechProblem) => void   // the rest will not be said
}

// Sentences said one after the other (speechQueue.ts)
export interface Voice {
  said: string
  speaking: boolean
  add: (sentence: string) => void
  close: () => void    // nothing more will come
  pause: () => void
  resume: () => void
  stop: () => void     // for good: it tells nothing more
}

export interface Parts {
  openMicrophone: (onSound: (samples: Float32Array) => void, onLost: () => void) => Promise<Microphone>
  transcribe: (recording: Blob) => Promise<{ text: string; stub: boolean }>
  voice: (events: VoiceEvents) => Voice
  // The whole answer, or null when there is none: the chat then says why
  ask: (question: string, hear: { onText: (piece: string) => void; onRestart: () => void }) => Promise<string | null>
  giveBack: (text: string) => void   // a question that nobody answers, when the conversation ends
  now: () => number
  onChange: (view: ConversationView) => void
}

interface Sentence {
  pieces: Float32Array[]
  ms: number
  voiced: number         // ms of voice so far: what a text covers
  over: boolean
  writing: boolean
  text: string | null
  covers: number
  asked: number          // the same for the last request, even if it failed
  took: number
  lastVoiceAt: number
  overVoice: boolean     // said while Echo was speaking, or just after
  interrupts: boolean    // an answer is waiting behind it
}

interface Question {
  text: string
  took: number | null
  saidAt: number
}

interface Exchange {
  question: Question
  voice: Voice
  sentences: string[]
  text: string
  askedAt: number
  firstAt: number        // its first complete sentence
  sounded: boolean
  over: boolean          // said, or not to be said any more
}

const codeOf = (error: unknown): string =>
  typeof error === 'object' && error !== null && 'code' in error ? String(error.code) : ''

export class Conversation {
  private readonly parts: Parts
  private readonly detector = new SpeechDetector()
  private view: ConversationView = OFF
  private microphone: Microphone | null = null
  private closed = false
  private before: Float32Array[] = []
  private sentence: Sentence | null = null
  private overflow = false   // the user is still saying a sentence that has already left: too long
  private said = ''          // by the voices before this one
  private next: Question | null = null
  private exchange: Exchange | null = null
  private asking = false
  private locked = false
  private falseAlarms = 0
  private echo = 0       // ms during which its voice may still be heard
  private idle = 0

  constructor(parts: Parts) {
    this.parts = parts
  }

  // --- what the user does ---------------------------------------------------------------------------------------

  start() {
    this.show({ phase: 'asking' })
    this.parts.openMicrophone((samples) => this.hear(samples), () => this.end({ problem: 'noMicrophone' })).then(
      (microphone) => {
        if (this.closed) return microphone.close()
        this.microphone = microphone
        this.refresh()
      },
      (error: unknown) => this.end({ problem: microphoneProblem(error) }),
    )
  }

  // A question typed meanwhile: answered aloud like the others, in place of what was being said
  say(text: string) {
    this.sentence = null
    this.forget()
    this.put({ text, took: null, saidAt: this.parts.now() })
  }

  hush() {
    this.silence()
    this.refresh()
  }

  lock(locked: boolean) {
    this.locked = locked
    this.askNext()
  }

  end(why: { note?: Note; problem?: DictationProblem; unanswered?: string } = {}) {
    if (why.unanswered) this.parts.giveBack(why.unanswered)
    if (this.closed) return   // the answer in progress has failed since
    this.closed = true
    this.sentence = null
    this.silence()
    this.microphone?.close()
    this.show({ ...OFF, note: why.note ?? null, problem: why.problem ? { from: 'dictation', problem: why.problem } : null })
  }

  // --- the microphone -------------------------------------------------------------------------------------------

  private hear(samples: Float32Array) {
    if (this.closed || !this.microphone) return
    const ms = (samples.length / this.microphone.rate) * 1000
    const speaking = this.exchange?.voice.speaking ?? false
    this.echo = speaking ? ECHO_TAIL_MS : Math.max(this.echo - ms, 0)
    if (speaking && !this.view.interruptible) return this.forget()
    this.detector.echoing = this.echo > 0
    const event = this.detector.push(loudness(samples), ms)
    if (this.overflow) {
      if (event === 'pause') this.forget()
      return
    }
    if (event === 'start') this.begin(ms)
    const sentence = this.sentence
    if (!sentence) return this.wait(samples, ms)
    sentence.pieces.push(samples)
    sentence.ms += ms
    if (this.detector.voice) {
      sentence.voiced += ms
      sentence.lastVoiceAt = this.parts.now()
      if (sentence.voiced - sentence.asked >= PREVIEW_MS) this.write(sentence)
    }
    if (event === 'end' || sentence.ms >= LONGEST_MS) {
      sentence.over = true
      if (this.detector.paused) this.forget()
      else {   // still speaking after 30 s
        this.overflow = true
        this.show({ note: 'tooLong' })
      }
    }
    if (event === 'pause' || sentence.over) this.write(sentence)
    this.refresh()
  }

  // What is being said does not count: the next voice starts a sentence
  private forget() {
    this.detector.reset()
    this.overflow = false
  }

  // Nobody speaks: the last moments are kept, and the microphone closes after two minutes
  private wait(samples: Float32Array, ms: number) {
    this.before.push(samples)
    while (this.before.length * ms > BEFORE_MS) this.before.shift()
    this.idle = this.view.phase === 'listening' ? this.idle + ms : 0
    if (this.idle >= IDLE_MS) this.end({ note: 'idle' })
  }

  private begin(ms: number) {
    this.show({ note: null, problem: null })
    if (this.sentence) {   // it was about to leave: the user goes on
      this.sentence.over = false
      return
    }
    const overVoice = this.echo > 0
    this.sentence = {
      pieces: this.before.slice(-Math.ceil((overVoice ? BEFORE_OVER_ECHO_MS : BEFORE_MS) / ms)), ms: 0, voiced: 0, over: false,
      writing: false, text: null, covers: 0, asked: 0, took: 0, lastVoiceAt: this.parts.now(), overVoice, interrupts: false,
    }
    this.before = []
    this.hold()
  }

  // The user speaks: the answer waits for the end of the sentence
  private hold() {
    if (!this.sentence || !this.exchange || this.exchange.over) return
    this.sentence.interrupts = true
    this.exchange.voice.pause()
  }

  // --- its text -------------------------------------------------------------------------------------------------

  // One request at a time, each with the whole sentence so far
  private write(sentence: Sentence) {
    if (sentence.writing) return
    if (sentence.text !== null && sentence.covers === sentence.voiced) return this.settle(sentence)
    const covers = sentence.voiced
    sentence.asked = covers
    const since = this.parts.now()
    const done = (then: () => void) => {
      if (this.sentence !== sentence) return   // the conversation is over, or something was typed
      sentence.writing = false
      then()
      this.refresh()
    }
    sentence.writing = true
    this.parts.transcribe(wavOf(sentence.pieces, this.microphone!.rate)).then(
      ({ text, stub }) => done(() => {
        Object.assign(sentence, { text: text.trim(), covers, took: this.parts.now() - since })
        this.show({ heard: isInvented(text) ? '' : text.trim(), stub })
        this.settle(sentence)
      }),
      (error: unknown) => done(() => this.unwritten(sentence, covers, apiProblem(codeOf(error)))),
    )
  }

  private settle(sentence: Sentence) {
    if (sentence.covers === sentence.voiced) {
      if (sentence.over) this.deliver(sentence, sentence.text ?? '')
    } else if (sentence.over || this.detector.paused) this.write(sentence)   // more was said meanwhile
  }

  private unwritten(sentence: Sentence, covers: number, problem: DictationProblem) {
    if (problem === 'notAvailable') return this.end({ problem })
    if (!sentence.over) return   // asked again at the next silence, or after more words
    if (covers !== sentence.voiced) return this.write(sentence)
    this.close()
    this.show({ problem: { from: 'dictation', problem } })
    if (sentence.interrupts) this.exchange?.voice.resume()
  }

  private close() {
    this.sentence = null
    this.show({ heard: '' })
  }

  private deliver(sentence: Sentence, text: string) {
    this.close()
    const said = sentence.overVoice ? `${this.said}\n${this.exchange?.voice.said ?? ''}` : ''
    const stop = isStop(text, said)
    const question = !stop && !isInvented(text) && !isOwnVoice(text, said)
    if (sentence.overVoice && (stop || question)) this.falseAlarms = 0   // the user can be heard over it
    if (stop) return this.silence()
    if (question) return this.put({ text, took: sentence.took, saidAt: sentence.lastVoiceAt })
    if (!sentence.interrupts) {
      if (isInvented(text) && sentence.voiced >= WORTH_A_WORD_MS) this.show({ note: 'notUnderstood' })
      return
    }
    if (sentence.overVoice) this.falseAlarms += 1
    if (this.falseAlarms >= FALSE_ALARMS) this.show({ interruptible: false, note: 'deaf' })
    this.exchange?.voice.resume()
  }

  // --- its answer -----------------------------------------------------------------------------------------------

  private put(question: Question) {
    this.leave()   // nobody wants the end of the previous answer any more
    const waiting = this.next   // said while Echo was still writing: the user goes on, both are one question
    this.next = waiting ? { ...question, text: `${waiting.text} ${question.text}` } : question
    this.show({ heard: this.next.text, durations: null })   // its answer will have its own
    this.askNext()
  }

  private leave() {
    if (!this.exchange || this.exchange.over) return
    this.exchange.over = true
    this.exchange.voice.stop()
  }

  // Neither the rest of this answer, nor the answer to a question that waits
  private silence() {
    this.leave()
    if (!this.next) return
    this.parts.giveBack(this.next.text)
    this.next = null
    this.show({ heard: '' })
  }

  // The chat answers one question at a time, and finishes the one it has started
  private askNext() {
    const question = this.next
    if (!question || this.asking || this.locked) return this.refresh()
    this.next = null
    this.asking = true
    const now = this.parts.now()
    const exchange: Exchange = {
      question, voice: null as unknown as Voice, sentences: [], text: '', askedAt: now, firstAt: now, sounded: false, over: false,
    }
    exchange.voice = this.voiceOf(exchange)
    this.said = this.exchange?.voice.said ?? ''
    this.exchange = exchange
    this.hold()
    this.show({ heard: '' })
    const answered = (whole: string | null) => {
      this.asking = false
      if (whole !== null && !exchange.over) this.finish(exchange, whole)
      if (whole === null && !this.next) {   // no answer: the conversation ends, unless the user is saying something else
        if (!this.sentence) return this.end({ unanswered: question.text })
        this.parts.giveBack(question.text)
        this.leave()
      }
      this.askNext()
    }
    this.parts.ask(question.text, {
      onText: (piece) => {
        exchange.text += piece
        this.speak(exchange, completeSentences(exchange.text, false))
      },
      onRestart: () => {
        exchange.text = ''
        this.restart(exchange)
      },
    }).then(answered, () => answered(null))
    this.refresh()
  }

  private voiceOf(exchange: Exchange): Voice {
    return this.parts.voice({
      onSound: (stub) => {
        if (!exchange.sounded) this.measure(exchange)
        if (stub) this.show({ stub })
        this.refresh()
      },
      onEnd: () => {
        exchange.over = true
        this.refresh()
      },
      onProblem: (problem) => {
        exchange.over = true
        this.show({ problem: { from: 'voice', problem } })
        this.refresh()
      },
    })
  }

  private speak(exchange: Exchange, sentences: string[]) {
    if (exchange.over) return
    for (const sentence of sentences.slice(exchange.sentences.length)) {
      if (exchange.sentences.length === 0) exchange.firstAt = this.parts.now()
      exchange.sentences.push(sentence)
      exchange.voice.add(sentence)
    }
  }

  // What was given to the voice is not the answer: it starts again
  private restart(exchange: Exchange) {
    const old = exchange.voice
    this.said += old.said
    exchange.sentences = []
    exchange.sounded = false
    exchange.voice = this.voiceOf(exchange)
    old.stop()
    this.hold()
    this.refresh()
  }

  // The stored answer is the one that counts: the code may have added a sentence, or written another one
  private finish(exchange: Exchange, whole: string) {
    const sentences = completeSentences(whole, true)
    if (exchange.sentences.some((sentence, i) => sentence !== sentences[i])) this.restart(exchange)
    this.speak(exchange, sentences)
    exchange.voice.close()
  }

  private measure(exchange: Exchange) {
    const { question: { took, saidAt }, askedAt, firstAt } = exchange
    const rounded = (ms: number) => Math.round(ms / 100) * 100
    const [total, wait, answer] = [this.parts.now() - saidAt, askedAt - saidAt, firstAt - askedAt].map(rounded)
    exchange.sounded = true
    this.show({ note: null, durations: { text: took && rounded(took), wait, answer, voice: Math.max(total - wait - answer, 0), total } })
  }

  // --- the screen -----------------------------------------------------------------------------------------------

  private phase(): Phase {
    if (this.closed) return 'off'
    if (!this.microphone) return 'asking'
    if (this.sentence) return this.sentence.over ? 'writing' : 'hearing'
    if (this.exchange && !this.exchange.over) return this.exchange.sounded ? 'speaking' : 'thinking'
    return this.next ? 'thinking' : 'listening'
  }

  private refresh() {
    this.show({ phase: this.phase() })
  }

  private show(change: Partial<ConversationView>) {
    const keys = Object.keys(change) as Array<keyof ConversationView>
    if (keys.every((key) => this.view[key] === change[key])) return
    this.view = { ...this.view, ...change }
    this.parts.onChange(this.view)
  }
}
