// Dictation of a question (VOI-02): microphone -> recording -> text given to `onText`. Nothing is sent to the
// chat from here: the user reads the text first (figures and names are easily misheard).
// The microphone is on between `start` and `stop` only. Cancelling, closing the panel (`active` false) or
// leaving the screen releases it and drops what was said.
// While `phase` is not « idle », the chat cannot send.

import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../api'
import { apiProblem, MAX_RECORDING_S, microphoneProblem, recordingType } from './recording'
import type { DictationProblem } from './recording'
import { transcribe } from './transcribe'

// The text is on the screen for this long before the chat can send it, or before a new recording can start: an
// Enter key held down, or a second click on « Arrêter », must not send it unread nor turn the microphone on again
const UNREAD_MS = 700

export type DictationPhase = 'idle' | 'asking' | 'recording' | 'transcribing'

// What the last dictation gave: a text in the field, or a problem
export type DictationResult = { kind: 'added'; stub: boolean } | { kind: 'problem'; problem: DictationProblem } | null

export interface Dictation {
  phase: DictationPhase
  seconds: number
  result: DictationResult
  start: () => void
  stop: () => void
  cancel: () => void
}

interface Session {
  cancelled: boolean
  stream: MediaStream | null
  recorder: MediaRecorder | null
}

function release(session: Session) {
  session.stream?.getTracks().forEach((track) => track.stop())
  session.stream = null
}

export function useDictation(active: boolean, onText: (text: string) => void): Dictation {
  const [phase, setPhase] = useState<DictationPhase>('idle')
  const [seconds, setSeconds] = useState(0)
  const [result, setResult] = useState<DictationResult>(null)
  // The question has left, the panel is closed or the chat is locked: the last message no longer applies
  const [wasActive, setWasActive] = useState(active)
  if (active !== wasActive) {
    setWasActive(active)
    if (!active) setResult(null)
  }
  const current = useRef<Session | null>(null)
  const deliver = useRef(onText)
  useEffect(() => {
    deliver.current = onText
  }, [onText])

  const finish = useCallback((next: DictationResult) => {
    current.current = null
    setPhase('idle')
    setResult(next)
  }, [])

  const cancel = useCallback(() => {
    const session = current.current
    if (!session) return
    session.cancelled = true
    if (session.recorder?.state === 'recording') session.recorder.stop()
    release(session)
    finish(null)
  }, [finish])

  const stop = useCallback(() => {
    const session = current.current
    if (session?.recorder?.state !== 'recording') return
    session.recorder.stop()   // « onstop » does the rest
    release(session)          // off at the click, whatever the recorder does
    setPhase('transcribing')
  }, [])

  const send = useCallback(async (session: Session, recording: Blob) => {
    if (recording.size === 0) return finish({ kind: 'problem', problem: 'silent' })
    setPhase('transcribing')
    let next: DictationResult
    let text = ''
    try {
      const heard = await transcribe(recording)
      text = heard.text.trim()
      next = text ? { kind: 'added', stub: heard.stub } : { kind: 'problem', problem: 'silent' }
    } catch (error) {
      next = { kind: 'problem', problem: error instanceof ApiError ? apiProblem(error.code) : 'failed' }
    }
    if (session.cancelled) return
    if (text) {
      deliver.current(text)
      await new Promise((done) => window.setTimeout(done, UNREAD_MS))
      if (session.cancelled) return
    }
    finish(next)
  }, [finish])

  const start = useCallback(async () => {
    if (current.current) return
    setResult(null)
    const type = typeof MediaRecorder === 'undefined' ? null : recordingType((t) => MediaRecorder.isTypeSupported(t))
    // Absent when the page is neither in https nor on this computer
    if (!type || !navigator.mediaDevices?.getUserMedia) return finish({ kind: 'problem', problem: 'unsupported' })
    const session: Session = { cancelled: false, stream: null, recorder: null }
    current.current = session
    setPhase('asking')
    try {
      session.stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (session.cancelled) return release(session)
      const recorder = new MediaRecorder(session.stream, { mimeType: type })
      session.recorder = recorder
      const parts: Blob[] = []
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) parts.push(event.data)
      }
      recorder.onstop = () => {
        release(session)
        if (!session.cancelled) void send(session, new Blob(parts, { type }))
      }
      recorder.onerror = () => {
        if (session.cancelled) return
        session.cancelled = true
        release(session)
        finish({ kind: 'problem', problem: 'failed' })
      }
      recorder.start()
      setSeconds(0)
      setPhase('recording')
    } catch (error) {
      release(session)
      if (!session.cancelled) finish({ kind: 'problem', problem: microphoneProblem(error) })
    }
  }, [finish, send])

  // The clock of the recording, which stops it before the limit of the API. The time is read, not counted: a busy
  // page skips some ticks
  useEffect(() => {
    if (phase !== 'recording') return
    const started = performance.now()
    const timer = window.setInterval(() => setSeconds(Math.floor((performance.now() - started) / 1000)), 250)
    return () => window.clearInterval(timer)
  }, [phase])
  useEffect(() => {
    if (phase === 'recording' && seconds >= MAX_RECORDING_S) stop()
  }, [phase, seconds, stop])

  // Never a microphone left on behind a closed panel, a locked chat or another screen
  useEffect(() => {
    if (!active) cancel()
  }, [active, cancel])
  useEffect(() => cancel, [cancel])

  return { phase, seconds, result, start: () => void start(), stop, cancel }
}
