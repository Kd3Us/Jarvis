// Text chat about the analysis shown on screen, in a side panel opened from the « Interroger
// Jarvis » button of the band (placed there with a portal, so it never covers the note).
// Read-only on the server side: the assistant can neither record a finding, validate nor
// export (validation stays a click). Every answer is plain text (Answer): no HTML, no link.
// The panel is not modal: the note and the toolbar stay usable. Closing it keeps the
// conversation, the draft and a pending question (the component stays mounted).

import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { ApiError, askChat, getChat, resetChat } from '../api'
import type { ChatMessage, ChatState } from '../types'
import { Answer } from './Answer'

const QUOTA_WAIT_SECONDS = 60

const TOOL_LABEL: Record<string, string> = {
  lire_document: 'relecture du PDF',
  calculer: 'calculer',
  rechercher_rag: 'recherche interne (données fictives)',
}

const SUGGESTIONS = [
  'Quel est le point le plus préoccupant, et d’où vient son chiffre ?',
  'Quelles actions attendent encore une validation ?',
  'Quels constats reposent sur des données fictives ?',
]

type Problem = { code: string; message: string }
type Signal = 'answer' | 'error' | null

function problemOf(error: unknown): Problem {
  if (error instanceof ApiError) return { code: error.code, message: error.message }
  return { code: 'unknown', message: 'Une erreur inattendue est survenue. Rechargez la page.' }
}

function ChatIcon() {
  // A page with a speech tail: questions about the report
  return (
    <svg className="chat-tab__icon" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" focusable="false">
      <path d="M4 3.5h16v13H10l-4.5 4v-4H4z" fill="none" stroke="currentColor" strokeWidth="1.8"
        strokeLinejoin="round" />
      <path d="M7.5 7.5h9M7.5 10.5h9M7.5 13.5h5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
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
  // Where the open button goes (the band); null until the band is mounted
  tabSlot: HTMLElement | null
}

export function Chat({ disabled, onBusy, open, onOpenChange, tabSlot }: Props) {
  const [state, setState] = useState<ChatState | null>(null)
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [problem, setProblem] = useState<Problem | null>(null)
  const [quotaLeft, setQuotaLeft] = useState(0)
  const [signal, setSignal] = useState<Signal>(null)
  const field = useRef<HTMLTextAreaElement>(null)
  const closeButton = useRef<HTMLButtonElement>(null)
  const tab = useRef<HTMLButtonElement>(null)
  const body = useRef<HTMLDivElement>(null)
  const lastAnswer = useRef<HTMLLIElement>(null)
  const openNow = useRef(open)
  const wasOpen = useRef(open)

  // The API keeps the conversation: a reload finds it again
  useEffect(() => {
    let cancelled = false
    getChat()
      .then((next) => !cancelled && setState(next))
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

  // The thread shows the beginning of the last answer
  const messages = state?.messages
  useEffect(() => {
    if (!open || !body.current) return
    const target = lastAnswer.current
    body.current.scrollTop = target ? Math.max(target.offsetTop - 12, 0) : body.current.scrollHeight
  }, [messages, open])

  const openPanel = () => {
    setSignal(null)
    onOpenChange(true)
  }
  const closePanel = () => onOpenChange(false)

  const max = state?.max_chars ?? 1000
  const question = draft.trim()
  const tooLong = question.length > max
  const canSend = !!state?.available && !disabled && !sending && quotaLeft <= 0 && question.length > 0 && !tooLong

  async function send() {
    if (!canSend) return
    setSending(true)
    setProblem(null)
    onBusy(true)
    let outcome: Signal = 'answer'
    try {
      const reply = await askChat(question)
      setState((current) => (current ? { ...current, messages: reply.messages } : current))
      setDraft('')   // only on success: a failed question stays in the field
    } catch (error) {
      outcome = 'error'
      const next = problemOf(error)
      setProblem(next)
      if (next.code === 'rate_limited') setQuotaLeft(QUOTA_WAIT_SECONDS)
    } finally {
      setSending(false)
      onBusy(false)   // the other buttons come back, even after an error
      if (openNow.current) window.setTimeout(() => field.current?.focus(), 0)
      else setSignal(outcome)   // answered while the panel was closed: the tab says so
    }
  }

  async function startOver() {
    setProblem(null)
    try {
      const reply = await resetChat()
      setState((current) => (current ? { ...current, messages: reply.messages } : current))
      field.current?.focus()
    } catch (error) {
      setProblem(problemOf(error))
    }
  }

  const lastAnswerIndex = messages ? messages.map((m) => m.role).lastIndexOf('assistant') : -1
  const tabStatus = sending ? 'Jarvis réfléchit…' : signal === 'answer' ? 'Réponse prête'
    : signal === 'error' ? 'Question non traitée' : null

  const tabButton = (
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
      <span className="chat-tab__label">Interroger Jarvis</span>
      {tabStatus && (
        <span className={`chat-tab__status${signal === 'error' ? ' chat-tab__status--error' : ''}`}>
          {tabStatus}
        </span>
      )}
    </button>
  )

  return (
    <>
      {tabSlot && createPortal(tabButton, tabSlot)}
      {/* Outside the panel, so it is heard even when the panel is closed */}
      <p className="visually-hidden" aria-live="polite">
        {signal === 'answer' ? 'Réponse de Jarvis prête : ouvrez « Interroger Jarvis » pour la lire.'
          : signal === 'error' ? 'La question à Jarvis n’a pas été traitée : ouvrez « Interroger Jarvis ».' : ''}
      </p>

      <aside
        id="chat-panel"
        className="chat-panel"
        hidden={!open}
        aria-labelledby="chat-title"
        onKeyDown={(event) => {
          if (event.key === 'Escape') {
            event.stopPropagation()
            closePanel()
          }
        }}
      >
        <header className="chat-panel__head">
          <h2 id="chat-title" className="chat-panel__title">Interroger Jarvis</h2>
          <div className="chat-panel__actions">
            <button type="button" className="button button--link"
              disabled={disabled || sending || !state || state.messages.length === 0}
              onClick={() => void startOver()}>
              Nouvelle conversation
            </button>
            <button ref={closeButton} type="button" className="button chat-panel__close" onClick={closePanel}>
              <CloseIcon />
              <span className="visually-hidden">Fermer le panneau (Échap)</span>
            </button>
          </div>
        </header>

        <div ref={body} className="chat-panel__body">
          {state === null ? (
            problem ? <p className="notice notice--error" role="alert">{problem.message}</p>
              : <p className="muted">Chargement de la discussion…</p>
          ) : !state.available ? (
            <p className="muted">{state.reason}</p>
          ) : (
            <>
              <p className="muted small">
                Jarvis répond à partir de cette analyse et cite ses sources. Il ne peut ni modifier un constat,
                ni valider, ni exporter : la validation reste un clic, dans la barre « Validation humaine ».
              </p>
              {!state.document_readable && (
                <p className="chat-panel__note small">
                  Texte du PDF non disponible pour une analyse rechargée : Jarvis répond à partir du compte rendu
                  seulement.
                </p>
              )}

              {state.messages.length === 0 && (
                <div className="chat-suggest">
                  <p className="small">Vous pouvez demander :</p>
                  <ul>
                    {SUGGESTIONS.map((text) => (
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
                  </ul>
                </div>
              )}

              {state.messages.length > 0 && (
                <ol className="chat__thread" role="log" aria-label="Conversation">
                  {state.messages.map((message: ChatMessage, i) => (
                    <li key={i} ref={i === lastAnswerIndex ? lastAnswer : undefined}
                      className={`chat__message chat__message--${message.role}`}>
                      <span className="chat__avatar" aria-hidden="true">{message.role === 'user' ? 'Vous' : 'J'}</span>
                      <p className="chat__who">{message.role === 'user' ? 'Vous' : 'Jarvis'}</p>
                      {message.role === 'user' ? <p className="chat__text">{message.text}</p>
                        : <Answer text={message.text} />}
                      {message.role === 'assistant' && (message.tools ?? []).length > 0 && (
                        <p className="chat__tools">
                          Outils utilisés : {(message.tools ?? []).map((t) => TOOL_LABEL[t] ?? t).join(', ')}
                        </p>
                      )}
                    </li>
                  ))}
                </ol>
              )}
            </>
          )}
        </div>

        {state?.available && (
          <footer className="chat-panel__foot">
            <div aria-live="polite">
              {sending && (
                <div className="notice chat__waiting" role="status">
                  <p className="notice__title">Jarvis réfléchit…</p>
                  <p className="small">
                    La première recherche dans les données internes peut prendre une trentaine de secondes,
                    et le quota Groq peut ralentir la réponse.
                  </p>
                </div>
              )}
            </div>

            {problem && (
              <div className={`notice ${problem.code === 'rate_limited' ? 'notice--quota' : 'notice--error'}`}
                role="alert">
                <p className="notice__title">
                  {problem.code === 'rate_limited' ? 'Quota Groq atteint' : 'Question non traitée'}
                </p>
                <p className="small">{problem.message}</p>
                <p className="small">Votre question est restée dans le champ.</p>
              </div>
            )}

            <form className="chat__form" onSubmit={(event) => {
              event.preventDefault()
              void send()
            }}>
              <label htmlFor="chat-question" className="visually-hidden">Votre question</label>
              <textarea
                id="chat-question"
                ref={field}
                className="chat__field"
                rows={3}
                placeholder="Posez une question sur cette analyse"
                value={draft}
                disabled={disabled || sending}
                aria-describedby="chat-help chat-count"
                aria-invalid={tooLong}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault()
                    void send()
                  }
                }}
              />
              <div className="chat__row">
                <p id="chat-help" className="muted small">Entrée pour envoyer, Maj + Entrée pour aller à la ligne.</p>
                <p id="chat-count" className={`small chat__count${tooLong ? ' is-over' : ''}`}>
                  {question.length} / {max}<span className="visually-hidden"> caractères</span>
                </p>
                <button type="submit" className="button button--primary chat__send" disabled={!canSend}>
                  {quotaLeft > 0 ? `Renvoyer possible dans ${quotaLeft} s` : 'Envoyer'}
                </button>
              </div>
            </form>
          </footer>
        )}
      </aside>
    </>
  )
}
