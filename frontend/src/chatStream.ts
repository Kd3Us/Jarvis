// A chat question answered word by word (UX-08): POST /api/analysis/chat with « Accept: text/event-stream ».
// The pieces are a preview. The answer is the « done » event, which has the body of the call without streaming; an
// API that does not stream answers with that body at once.

import { ApiError, askingBody, getChat, readBody } from './api'
import { eventReader } from './eventReader'
import type { ChatMessage, ChatReply, ChatState } from './types'

// The connection ended before the answer. The API goes on alone: it stores the whole answer, or nothing.
export const STREAM_CUT = 'stream_cut'
// Is it worth reading the conversation again? `chat_busy`: when a connection fails before any answer, the browser may
// send the request a second time by itself, and the API then says that the first one is still running
export const mayFinishAlone = (code: string): boolean => code === STREAM_CUT || code === 'chat_busy'
const POLL_MS = 1000
const MAX_FAILED_POLLS = 3

export interface AnswerListener {
  onText: (piece: string) => void
  // The pieces were not the answer: forget them. `tools`: what the model is using
  onRestart: (tools: string[]) => void
}

export async function askChatLive(question: string, listener: AnswerListener, spoken?: boolean): Promise<ChatReply> {
  let response: Response
  try {
    response = await fetch('/api/analysis/chat', {
      method: 'POST',
      headers: { 'X-Echo': '1', 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: askingBody(question, spoken),
    })
  } catch {
    // Echo stopped, or the connection was lost while the model was still thinking: settledChat() tells which
    throw new ApiError(0, STREAM_CUT, 'The connection ended before the answer.')
  }
  const type = response.headers.get('content-type') ?? ''
  if (!response.ok || !type.startsWith('text/event-stream') || !response.body) return readBody<ChatReply>(response)

  const end: { reply?: ChatReply; failure?: ApiError } = {}
  const push = eventReader(({ name, data }) => {
    const value = JSON.parse(data) as { text?: string; tools?: string[]; code?: string; message?: string }
    if (name === 'delta') listener.onText(value.text ?? '')
    else if (name === 'restart') listener.onRestart(value.tools ?? [])
    else if (name === 'done') end.reply = value as unknown as ChatReply
    else if (name === 'error') end.failure = new ApiError(0, value.code ?? 'unknown', value.message ?? '')
  })
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  try {
    while (!end.reply && !end.failure) {
      const part = await reader.read()
      if (part.done) break
      push(decoder.decode(part.value, { stream: true }))
    }
    void reader.cancel()
  } catch {
    // Cut: the end without « done » below
  }
  if (end.failure) throw end.failure
  if (!end.reply) throw new ApiError(0, STREAM_CUT, 'The connection ended before the answer.')
  return end.reply
}

// After a cut: the conversation once the API has finished the question. The question is never sent again from here.
export async function settledChat(stillWanted: () => boolean): Promise<ChatState | null> {
  for (let failed = 0; stillWanted();) {
    try {
      const state = await getChat()
      if (!state.busy) return state
      failed = 0
    } catch (error) {
      failed += 1
      if (failed >= MAX_FAILED_POLLS) throw error
    }
    await new Promise((resolve) => window.setTimeout(resolve, POLL_MS))
  }
  return null
}

// Is the question the last exchange stored, and a new one? The same question may have been asked before.
export function wasAnswered(before: ChatMessage[], after: ChatMessage[], question: string): boolean {
  const asked = after[after.length - 2]
  return asked?.role === 'user' && asked.text === question && JSON.stringify(after) !== JSON.stringify(before)
}
