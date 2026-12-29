// The live conversation of the chat panel (VOI-06): the browser given to voice/conversation.ts, and its state given to React.
// The microphone is on from `start` to `end` only: closing the panel, another analysis or leaving the screen ends it.

import { useCallback, useEffect, useRef, useState } from 'react'
import { Conversation, OFF } from './conversation'
import type { ConversationView, Parts } from './conversation'
import { openMicrophone } from './microphone'
import { SpeechQueue } from './speechQueue'
import { transcribe } from './transcribe'

export interface LiveConversation extends ConversationView {
  on: boolean
  start: () => void
  end: () => void
  hush: () => void   // silence Echo, and go on listening
  say: (text: string) => void
}

// `available`: there is an analysis to talk about, and the panel is open. `locked`: no question may leave now
export function useConversation(available: boolean, locked: boolean, chat: Pick<Parts, 'ask' | 'giveBack'>): LiveConversation {
  const [view, setView] = useState<ConversationView>(OFF)
  const current = useRef<Conversation | null>(null)
  const latest = useRef({ chat, locked })
  useEffect(() => {
    latest.current = { chat, locked }
  })

  const start = useCallback(() => {
    if (current.current) return
    const conversation = new Conversation({
      openMicrophone,
      transcribe,
      voice: (events) => new SpeechQueue(events),
      ask: (question, hear) => latest.current.chat.ask(question, hear),
      giveBack: (text) => latest.current.chat.giveBack(text),
      now: () => performance.now(),
      onChange: (next) => {
        setView(next)
        if (next.phase === 'off') current.current = null
      },
    })
    current.current = conversation
    conversation.lock(latest.current.locked)
    conversation.start()
  }, [])

  const end = useCallback(() => current.current?.end(), [])
  const hush = useCallback(() => current.current?.hush(), [])
  const say = useCallback((text: string) => current.current?.say(text), [])

  useEffect(() => current.current?.lock(locked), [locked])
  useEffect(() => {
    if (!available) end()
  }, [available, end])
  useEffect(() => end, [end])

  return { ...view, on: view.phase !== 'off', start, end, hush, say }
}
