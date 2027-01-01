// Text chat about the analysis shown on screen, in a floating panel opened from the round
// « Ask Echo » button at the bottom right of the screen.
// Read-only on the server side: the assistant can neither record a finding, validate nor
// export (validation stays a click). Every answer is plain text (Answer): no HTML, no link.
// The panel is not modal: the note and the toolbar stay usable. Closing it keeps the
// conversation, the draft and a pending question (the component stays mounted).
// The answers, the unavailability reason and some error messages come from the backend, in French.

import { useEffect, useRef, useState } from 'react'
import type { ClipboardEvent } from 'react'
import { ApiError, getChat, resetChat } from '../api'
import { askChatLive, mayFinishAlone, settledChat, wasAnswered } from '../chatStream'
import { withoutOpenFigure } from '../eventReader'
import { chatError, UNEXPECTED_CODE } from '../errors'
import { joinDraft } from '../voice/recording'
import type { Parts } from '../voice/conversation'
import { useConversation } from '../voice/useConversation'
import { useDictation } from '../voice/useDictation'
import { ConversationBar } from './Conversation'
import { DictationStatus, MicButton } from './Dictation'
import { useT } from '../i18n/useT'
import { flushSync } from 'react-dom'
import { askAboutImage } from '../image/askAboutImage'
import { pastedImage } from '../image/pastedImage'
import type { AttachedImage } from '../image/prepareImage'
import { useAttachedImage } from '../image/useAttachedImage'
import { AttachedImageStatus, AttachImageButton } from './ImageQuestion'
import type { ChatMessage, ChatState } from '../types'
import { Answer } from './Answer'
import { ReadButton, VoiceBar } from './ReadAloud'
import { useReadAloud } from '../voice/useReadAloud'

const QUOTA_WAIT_SECONDS = 60

type Problem = { code: string; message: string }
type Signal = 'answer' | 'error' | null
type Hearing = Parameters<Parts['ask']>[1]   // VOI-06: the live conversation, which says the answer while it is written

// UX-08: the question being answered and what the model has written so far
interface Live {
  question: string
  text: string
  tools: string[]
}

const lastWords = (messages: ChatMessage[]) => messages[messages.length - 1]?.text ?? ''

function problemOf(error: unknown): Problem {
  if (error instanceof ApiError) return { code: error.code, message: error.message }
  return { code: UNEXPECTED_CODE, message: '' }
}

// 1. Icons (taken from the mock-up)
function ChatIcon() {
  // A speech bubble with three dots
  return (
    <svg className="chat-tab__icon" viewBox="0 0 24 24" width="25" height="25" fill="none" aria-hidden="true"
      focusable="false">
      <path d="M5 5.75h14v10.5H11l-4.5 3v-3H5z" stroke="currentColor" strokeLinejoin="round" strokeWidth="1.5" />
      <path d="M9 10.75h.01M12 10.75h.01M15 10.75h.01" stroke="currentColor" strokeLinecap="round" strokeWidth="2" />
    </svg>
  )
}

function SparkIcon() {
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden="true" focusable="false">
      <path d="M12 3.5c.35 4.5 2 6.15 6.5 6.5-4.5.35-6.15 2-6.5 6.5-.35-4.5-2-6.15-6.5-6.5 4.5-.35 6.15-2 6.5-6.5Z"
        stroke="currentColor" strokeLinejoin="round" strokeWidth="1.5" />
      <path d="M18.5 15.5c.12 1.75.75 2.38 2.5 2.5-1.75.12-2.38.75-2.5 2.5-.12-1.75-.75-2.38-2.5-2.5 1.75-.12 2.38-.75 2.5-2.5Z"
        fill="currentColor" />
    </svg>
  )
}

function SendIcon() {
  return (
    <svg viewBox="0 0 24 24" width="17" height="17" fill="none" aria-hidden="true" focusable="false">
      <path d="m5 5 14 7-14 7 2-7-2-7Z" stroke="currentColor" strokeLinejoin="round" strokeWidth="1.5" />
      <path d="M7 12h7" stroke="currentColor" strokeLinecap="round" strokeWidth="1.5" />
    </svg>
  )
}

function CloseIcon() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">
      <path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}

interface Props {
  // Something else is running (analysis, loading, decision): no question meanwhile
  disabled: boolean
  // Tells the screen to lock launching, loading and validating while a question runs
  onBusy: (busy: boolean) => void
  open: boolean
  onOpenChange: (open: boolean) => void
  // Suggested before the first question (UX-07, report/questions.ts): they come from the findings on the screen
  questions?: string[]
}

export function Chat({ disabled, onBusy, open, onOpenChange, questions = [] }: Props) {
  const { t } = useT()
  const [state, setState] = useState<ChatState | null>(null)
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [live, setLive] = useState<Live | null>(null)
  const [reconnecting, setReconnecting] = useState(false)
  const [problem, setProblem] = useState<Problem | null>(null)
  const [quotaLeft, setQuotaLeft] = useState(0)
  const [signal, setSignal] = useState<Signal>(null)
  const photo = useAttachedImage()
  const field = useRef<HTMLTextAreaElement>(null)
  const closeButton = useRef<HTMLButtonElement>(null)
  const tab = useRef<HTMLButtonElement>(null)
  const body = useRef<HTMLDivElement>(null)
  const lastAnswer = useRef<HTMLLIElement>(null)
  const liveAnswer = useRef<HTMLLIElement>(null)
  const saying = useRef<HTMLLIElement>(null)
  const follow = useRef(true)   // until the user scrolls: the thread then stays where it is
  const mounted = useRef(true)
  const openNow = useRef(open)
  const wasOpen = useRef(open)

  // The API keeps the conversation: a reload finds it again, and waits for the answer of a question still running
  useEffect(() => {
    let cancelled = false
    getChat()
      .then((next) => {
        if (!cancelled) setState(next)
        return next.busy ? settledChat(() => !cancelled) : null
      })
      .then((settled) => settled && !cancelled && setState(settled))
      .catch((error) => !cancelled && setProblem(problemOf(error)))
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (quotaLeft <= 0) return
    const timer = window.setTimeout(() => setQuotaLeft((s) => s - 1), 1000)
    return () => window.clearTimeout(timer)
  }, [quotaLeft])

  // Focus: into the field on opening, back to the tab on closing
  useEffect(() => {
    openNow.current = open
    if (open) {
      const target = field.current && !field.current.disabled ? field.current : closeButton.current
      target?.focus()
    } else if (wasOpen.current) {
      tab.current?.focus()
    }
    wasOpen.current = open
  }, [open])

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])

  // The thread shows the beginning of the last answer
  const messages = state?.messages
  useEffect(() => {
    if (!open || !body.current || !follow.current) return
    const target = lastAnswer.current
    body.current.scrollTop = target ? Math.max(target.offsetTop - 12, 0) : body.current.scrollHeight
  }, [messages, open])

  // Also while it is being written: its first line goes up to the top, then the text grows below
  useEffect(() => {
    if (!open || !live || !body.current || !liveAnswer.current || !follow.current) return
    body.current.scrollTop = Math.max(liveAnswer.current.offsetTop - 12, 0)
  }, [live, open])

  const openPanel = () => {
    if (signal) follow.current = true   // something new to show, wherever the thread was left
    setSignal(null)
    onOpenChange(true)
  }
  const closePanel = () => onOpenChange(false)

  // VOI-06: the microphone stays open, a sentence leaves alone after a silence, and Echo answers aloud
  const conversation = useConversation(open && !!state?.available, disabled || photo.preparing, {
    ask: askEcho,
    giveBack: (text) => setDraft((typed) => joinDraft(typed, text)),   // no answer: to be sent again
  })
  const heard = conversation.heard
  useEffect(() => {
    if (heard) saying.current?.scrollIntoView?.({ block: 'nearest' })   // what the user is saying ends the thread
  }, [heard])

  // VOI-05: the voice of the answers. A field that is disabled loses the keyboard: it gets it back after the answer,
  // unless the user went elsewhere. « Escape » then closes the panel, which stops the voice
  const voice = useReadAloud(open, sending, messages, conversation.on)
  const wasSending = useRef(false)
  useEffect(() => {
    const lost = document.activeElement === null || document.activeElement === document.body
    if (wasSending.current && !sending && openNow.current && lost) field.current?.focus()
    wasSending.current = sending
  }, [sending])

  const max = state?.max_chars ?? 1000
  const question = draft.trim()
  // VOI-02: the dictated text joins the draft; it is read, then sent like a typed one
  const dictation = useDictation(open && !!state?.available && !disabled && !sending, (text) => {
    setDraft((typed) => joinDraft(typed, text))
    window.setTimeout(() => field.current?.focus(), 0)
  })
  const tooLong = question.length > max
  const canSend = !!state?.available && !disabled && !sending && quotaLeft <= 0 && question.length > 0 && !tooLong
    && dictation.phase === 'idle'

  // UX-12: Ctrl+V anywhere in the panel does what the button of the image does
  function pasteImage(event: ClipboardEvent) {
    const file = pastedImage(event.clipboardData)
    if (!file || !state?.available || disabled || sending) return
    event.preventDefault()
    void photo.attach(file)
    imageChanged()
  }

  // REV-02: another image, or none: an error about the previous one is over. The wait after too many requests is not.
  function imageChanged() {
    setProblem((current) => (current?.code === 'rate_limited' ? current : null))
    field.current?.focus()
  }

  // With an image attached, the question goes with it to a separate call, which does not know the analysis (D62)
  async function askAboutPhoto(asked: string, image: AttachedImage, hear?: Hearing): Promise<string | null> {
    setSending(true)
    setProblem(null)
    onBusy(true)
    let outcome: Signal = 'answer'
    let answer: string | null = null
    try {
      const reply = await askAboutImage(asked, image.dataUrl)
      setState((current) => (current ? { ...current, messages: reply.messages } : current))
      answer = lastWords(reply.messages)
      if (!hear) setDraft('')   // the image stays: the next question is about it too
    } catch (error) {
      outcome = 'error'
      notAnswered(error)
    } finally {
      flushSync(() => setSending(false))   // the field is enabled again at once
      onBusy(false)
      // Disabled, it had lost the keyboard: it gets it back, unless the user went elsewhere
      const lost = document.activeElement === null || document.activeElement === document.body
      if (!openNow.current) setSignal(outcome)
      else if (lost) field.current?.focus()
    }
    return answer
  }

  async function send() {
    if (!canSend) return
    if (photo.preparing) return   // it would go without the image, to the analysis
    if (!conversation.on) return askEcho(question)
    setDraft('')
    conversation.say(question)   // answered aloud, like the spoken ones
  }

  // The reason is shown. A typed question is still in the field; the conversation gives back a spoken one
  function notAnswered(error: unknown) {
    const next = problemOf(error)
    setProblem(next)
    if (next.code === 'rate_limited') setQuotaLeft(QUOTA_WAIT_SECONDS)
  }

  // One question, typed or spoken (`hear`). Gives the words of the answer, or null when there is none
  async function askEcho(asked: string, hear?: Hearing): Promise<string | null> {
    if (hear && quotaLeft > 0) return null   // the button of the field waits too, and the screen says why
    if (photo.image) return askAboutPhoto(asked, photo.image, hear)
    setSending(true)
    setProblem(null)
    setLive({ question: asked, text: '', tools: [] })
    follow.current = true
    onBusy(true)
    let outcome: Signal = 'answer'
    let answer: string | null = null
    try {
      const reply = await askChatLive(asked, {
        onText: (piece) => {
          setLive((now) => now && { ...now, text: now.text + piece, tools: [] })
          hear?.onText(piece)
        },
        onRestart: (tools) => {
          setLive((now) => now && { ...now, text: '', tools })
          hear?.onRestart()
        },
      }, hear && true).catch((error: unknown) => recover(error, asked))
      setState((current) => (current ? { ...current, messages: reply.messages } : current))
      answer = lastWords(reply.messages)
      if (!hear) setDraft('')   // only on success: a failed question stays in the field
    } catch (error) {
      outcome = 'error'
      notAnswered(error)
    } finally {
      setLive(null)
      setReconnecting(false)
      setSending(false)
      onBusy(false)   // the other buttons come back, even after an error
      if (!openNow.current) setSignal(outcome)   // answered while the panel was closed: the tab says so
    }
    return answer
  }

  // A cut connection: Echo finishes the question alone. Its whole answer is read again, never the half received.
  async function recover(error: unknown, asked: string): Promise<{ messages: ChatMessage[] }> {
    if (!(error instanceof ApiError) || !mayFinishAlone(error.code)) throw error
    setReconnecting(true)
    setLive({ question: asked, text: '', tools: [] })
    const settled = await settledChat(() => mounted.current)
    if (!settled || !wasAnswered(messages ?? [], settled.messages, asked)) throw error
    return settled
  }

  async function startOver() {
    setProblem(null)
    try {
      const reply = await resetChat()
      conversation.hush()
      photo.remove()
      setState((current) => (current ? { ...current, messages: reply.messages } : current))
      field.current?.focus()
    } catch (error) {
      setProblem(problemOf(error))
    }
  }

  // The wheel, a finger, the scroll bar or the keyboard
  const stopFollowing = () => {
    follow.current = false
  }
  const liveText = live ? withoutOpenFigure(live.text) : ''
  const lastAnswerIndex = messages ? messages.map((m) => m.role).lastIndexOf('assistant') : -1
  const tabStatus = sending ? t.chat.thinking : signal === 'answer' ? t.chat.ready
    : signal === 'error' ? t.chat.notHandled : null
  const problemText = problem ? chatError(problem.code, problem.message, t) : null
  const problemLang = problemText?.fromServer ? 'fr' : undefined

  return (
    <>
      {/* 2. Round bubble at the bottom right: opens the panel */}
      <button
        ref={tab}
        type="button"
        className={`chat-tab${signal ? ' has-signal' : ''}`}
        hidden={open}
        aria-expanded={open}
        aria-controls="chat-panel"
        onClick={openPanel}
      >
        <ChatIcon />
        <span className="chat-tab__dot" aria-hidden="true" />
        <span className="visually-hidden">{t.chat.open}</span>
        {tabStatus && (
          <span className={`chat-tab__status${signal === 'error' ? ' chat-tab__status--error' : ''}`}>
            {tabStatus}
          </span>
        )}
      </button>

      {/* Outside the panel, so it is heard even when the panel is closed */}
      <p className="visually-hidden" aria-live="polite">
        {signal === 'answer' ? t.chat.liveAnswer : signal === 'error' ? t.chat.liveError : ''}
      </p>

      <aside
        id="chat-panel"
        className="chat-panel"
        hidden={!open}
        aria-labelledby="chat-title"
        onPaste={pasteImage}
        onKeyDown={(event) => {
          if (event.key === 'Escape') {
            event.stopPropagation()
            closePanel()
          }
        }}
      >
        {/* 3. Dark header of the panel */}
        <header className="chat-panel__head">
          <div className="chat-panel__who">
            <span className="chat-panel__avatar" aria-hidden="true"><SparkIcon /></span>
            <div>
              <h2 id="chat-title" className="chat-panel__title">{t.chat.title}</h2>
              <p className="chat-panel__sub">{photo.image ? t.image.subtitle : t.chat.subtitle}</p>
            </div>
          </div>
          <div className="chat-panel__actions">
            <button type="button" className="chat-panel__reset"
              disabled={disabled || sending || !state || state.messages.length === 0}
              onClick={() => void startOver()}>
              {t.chat.reset}
            </button>
            <button ref={closeButton} type="button" className="chat-panel__close" onClick={closePanel}>
              <CloseIcon />
              <span className="visually-hidden">{t.chat.close}</span>
            </button>
          </div>
        </header>

        <div ref={body} className="chat-panel__body"
          onWheel={stopFollowing} onTouchMove={stopFollowing} onPointerDown={stopFollowing} onKeyDown={stopFollowing}>
          {state === null ? (
            problemText ? <p className="notice notice--error" role="alert" lang={problemLang}>{problemText.message}</p>
              : <p className="muted">{t.chat.loading}</p>
          ) : !state.available ? (
            <p className="muted" lang="fr">{state.reason}</p>
          ) : (
            <>
              <p className="chat-panel__label">{t.chat.conversation}</p>
              <p className="muted small">{t.chat.intro}</p>
              {/* English only: the answers are written in French */}
              {t.app.contentNotice && <p className="muted small">{t.app.contentNotice}</p>}
              {!state.document_readable && (
                <p className="chat-panel__note small">{t.chat.noPdfText}</p>
              )}
              {state.messages.some((message) => message.restored) && (
                <p className="chat-panel__note small">{t.chat.restored}</p>
              )}

              {state.messages.length === 0 && !live && (
                <div className="chat-suggest">
                  {questions.length > 0 && <p className="small muted">{t.chat.suggested}</p>}
                  {questions.length > 0 && <ul>
                    {questions.map((text) => (
                      <li key={text}>
                        <button type="button" className="chat-suggest__item" disabled={disabled || sending}
                          onClick={() => {
                            setDraft(text)
                            field.current?.focus()
                          }}>
                          {text}
                        </button>
                      </li>
                    ))}
                  </ul>}
                </div>
              )}

              {(state.messages.length > 0 || live || heard) && (
                <ol className="chat__thread" role="log" aria-label={t.chat.conversation} aria-busy={live !== null}
                  aria-live={conversation.on ? 'off' : undefined}>
                  {state.messages.map((message: ChatMessage, i) => (
                    <li key={i} ref={i === lastAnswerIndex ? lastAnswer : undefined}
                      className={`chat__message chat__message--${message.role}${message.restored ? ' chat__message--restored' : ''}`}>
                      {/* 4. Bubbles: you on the right, Echo on the left */}
                      <p className="visually-hidden">
                        {message.role === 'user' ? t.chat.you : 'Echo'}{message.restored && ` ${t.chat.fromFile}`}
                      </p>
                      {message.role === 'user' ? <p className="chat__text">{message.text}</p>
                        : <Answer text={message.text} />}
                      {message.role === 'assistant' && (message.tools ?? []).length > 0 && (
                        <p className="chat__tools">
                          {t.chat.toolsUsed}{(message.tools ?? []).map((tool) => t.chat.toolLabel[tool] ?? tool).join(', ')}
                        </p>
                      )}
                      {message.role === 'assistant' && !conversation.on && <ReadButton voice={voice} at={i} text={message.text} />}
                    </li>
                  ))}
                  {/* UX-08: plain text like the others. aria-busy: read aloud once, when it is complete */}
                  {live && (
                    <>
                      <li className="chat__message chat__message--user">
                        <p className="visually-hidden">{t.chat.you}</p>
                        <p className="chat__text">{live.question}</p>
                      </li>
                      <li ref={liveAnswer} className="chat__message chat__message--assistant">
                        <p className="visually-hidden">Echo</p>
                        {liveText.trim() ? <Answer text={liveText} /> : (
                          <p className="answer chat__writing">
                            {live.tools.some((tool) => tool in t.chat.toolLabel)
                              ? `${t.chat.working}${live.tools.flatMap((tool) => t.chat.toolLabel[tool] ?? []).join(', ')}…`
                              : '…'}
                          </p>
                        )}
                      </li>
                    </>
                  )}
                  {heard && (
                    <li ref={saying} className="chat__message chat__message--user chat__message--heard">
                      <p className="visually-hidden">{t.conversation.saying}</p>
                      <p className="chat__text">{heard}</p>
                    </li>
                  )}
                </ol>
              )}
            </>
          )}
        </div>

        {state?.available && (
          <footer className="chat-panel__foot">
            <div aria-live="polite">
              {sending && !liveText.trim() && !conversation.on && (
                <div className="notice chat__waiting" role="status">
                  <p className="notice__title">{reconnecting ? t.chat.reconnecting : t.chat.thinking}</p>
                  {live?.tools.includes('rechercher_rag') && <p className="small">{t.chat.waitNote}</p>}
                </div>
              )}
            </div>

            {problem && problemText && (
              <div className={`notice ${problem.code === 'rate_limited' ? 'notice--quota' : 'notice--error'}`}
                role="alert">
                <p className="notice__title">{problemText.title}</p>
                <p className="small" lang={problemLang}>{problemText.message}</p>
                <p className="small">{t.chat.keptInField}</p>
              </div>
            )}

            <DictationStatus dictation={dictation} onCancel={() => field.current?.focus()} />

            <form className="chat__form" onSubmit={(event) => {
              event.preventDefault()
              void send()
            }}>
              {/* 5. Field + send button in the same box */}
              <label htmlFor="chat-question" className="visually-hidden">{t.chat.fieldLabel}</label>
              <AttachedImageStatus photo={photo} disabled={sending} onRemoved={imageChanged} />
              <div className="chat__box">
                <AttachImageButton photo={photo} disabled={disabled || sending} onChosen={imageChanged} />
                <textarea
                  id="chat-question"
                  ref={field}
                  className="chat__field"
                  rows={2}
                  placeholder={photo.image ? t.image.placeholder : t.chat.placeholder}
                  value={draft}
                  disabled={disabled || sending}
                  aria-describedby={photo.image ? 'chat-image chat-help chat-count' : 'chat-help chat-count'}
                  aria-invalid={tooLong}
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                      event.preventDefault()
                      if (!event.repeat) void send()
                    }
                  }}
                />
                <MicButton dictation={dictation} disabled={disabled || sending || conversation.on} />
                <button type="submit" className="chat__send" disabled={!canSend}
                  aria-label={quotaLeft > 0 ? t.chat.resendIn(quotaLeft) : t.chat.send}>
                  {quotaLeft > 0 ? `${quotaLeft} s` : <SendIcon />}
                </button>
              </div>
              <div className="chat__row">
                <p id="chat-help" className="muted small">{t.chat.help}</p>
                <p id="chat-count" className={`small chat__count${tooLong ? ' is-over' : ''}`}>
                  {question.length} / {max}<span className="visually-hidden">{t.chat.characters}</span>
                </p>
              </div>
            </form>
            <ConversationBar live={conversation} disabled={!conversation.on && (disabled || sending || dictation.phase !== 'idle')} />
            {!conversation.on && <VoiceBar voice={voice} />}
          </footer>
        )}
      </aside>
    </>
  )
}
