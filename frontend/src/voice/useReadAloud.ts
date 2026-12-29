// The answers of the chat read aloud (VOI-05): one voice at a time, part by part, the next part asked while the
// previous one speaks. `stop` silences the player during the call: nothing is awaited, and a sound that arrives
// later is never played. Closing the panel and sending a question both stop the voice, each on its own.

import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../api'
import type { ChatMessage } from '../types'
import { keepVoiceAnswers, voiceAnswersOn } from './preference'
import { speak } from './speak'
import type { Speech } from './speak'
import { speechParts, speechProblem } from './speechParts'
import type { SpeechProblem } from './speechParts'

// Place of a message in the thread, and what its reading is doing
export type Reading =
  | { at: number; state: 'preparing' | 'speaking' }
  | { at: number; state: 'problem'; problem: SpeechProblem }
  | null

export interface ReadAloud {
  reading: Reading
  stub: boolean   // the last sound was the fixed one of the development mode
  on: boolean
  setOn: (on: boolean) => void
  play: (at: number, text: string) => void
  stop: () => void
}

interface Run {
  stopped: boolean
  player: HTMLAudioElement | null
}

class Blocked extends Error {}

function problemOf(error: unknown): SpeechProblem {
  if (error instanceof ApiError) return speechProblem(error.code)
  return error instanceof Blocked ? 'blocked' : 'failed'
}

// Off for good: without its source, the « play » key of the keyboard cannot start the sound again
function silence(player: HTMLAudioElement) {
  player.pause()
  player.removeAttribute('src')
  player.load()
}

// Ends with the sound. A stopped run is left there: its player is silent and nobody waits for it any more.
function playSound(run: Run, speech: Speech, onStart: () => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const player = new Audio(`data:audio/wav;base64,${speech.audio}`)
    run.player = player
    player.onended = () => resolve()
    player.onerror = () => reject(new Error('sound'))
    player.play().then(onStart, (error: unknown) => {
      reject(error instanceof Error && error.name === 'NotAllowedError' ? new Blocked() : new Error('sound'))
    })
  })
}

export function useReadAloud(open: boolean, sending: boolean, messages: ChatMessage[] | undefined): ReadAloud {
  const [reading, setReading] = useState<Reading>(null)
  const [stub, setStub] = useState(false)
  const [on, setOnState] = useState(voiceAnswersOn)
  const current = useRef<Run | null>(null)
  const known = useRef<ChatMessage[] | undefined>(undefined)

  const stop = useCallback(() => {
    const run = current.current
    if (!run) return
    run.stopped = true
    if (run.player) silence(run.player)
    current.current = null
    setReading(null)
  }, [])

  const read = useCallback(async (run: Run, at: number, text: string) => {
    const parts = speechParts(text)
    let problem: SpeechProblem | null = null
    try {
      let next = parts.length > 0 ? speak(parts[0]) : null
      for (let i = 0; next; i += 1) {
        const speech = await next
        if (run.stopped) return
        next = i + 1 < parts.length ? speak(parts[i + 1]) : null
        next?.catch(() => {})   // reported when its turn comes, not while the previous part speaks
        await playSound(run, speech, () => {
          if (run.stopped) return
          setStub(speech.stub)
          setReading({ at, state: 'speaking' })
        })
        if (run.stopped) return
      }
    } catch (error) {
      problem = problemOf(error)
    }
    if (run.stopped) return
    if (!problem) current.current = null   // kept after a problem: the next `stop` takes its message away
    setReading(problem ? { at, state: 'problem', problem } : null)
  }, [])

  const play = useCallback((at: number, text: string) => {
    stop()
    const run: Run = { stopped: false, player: null }
    current.current = run
    setStub(false)
    setReading({ at, state: 'preparing' })
    void read(run, at, text)
  }, [read, stop])

  const setOn = useCallback((next: boolean) => {
    setOnState(next)
    keepVoiceAnswers(next)
    if (!next) stop()
  }, [stop])

  useEffect(() => {
    if (!open) stop()
  }, [open, stop])
  useEffect(() => {
    if (sending) stop()
  }, [sending, stop])
  useEffect(() => stop, [stop])

  // A new list: a new answer (read when the user asked for it), or a new conversation. The list found when the
  // screen opens is never read by itself.
  useEffect(() => {
    const before = known.current
    known.current = messages
    if (!before || before === messages) return
    stop()
    const last = (messages?.length ?? 0) - 1
    if (!on || !open || sending || !messages || messages[last]?.role !== 'assistant') return
    const timer = window.setTimeout(() => play(last, messages[last].text), 0)   // once the answer is on the screen
    return () => window.clearTimeout(timer)
  }, [messages, on, open, sending, play, stop])

  return { reading, stub, on, setOn, play, stop }
}
