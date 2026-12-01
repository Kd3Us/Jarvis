import { useEffect, useRef, useState } from 'react'
import { ApiError, SAVED_FILE_URL, decide, getView, loadExample, loadSaved, startAnalysis } from './api'
import { Chat } from './components/Chat'
import { DropZone } from './components/DropZone'
import { Empty } from './components/Empty'
import { Results } from './components/Results'
import { Running } from './components/Running'
import { Validation } from './components/Validation'
import type { View } from './types'

const POLL_MS = 1000

type Refusal = { name: string; message: string }

function messageOf(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Une erreur inattendue est survenue. Rechargez la page.'
}

function timeNow(): string {
  return new Date().toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
}

export default function App() {
  const [view, setView] = useState<View | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [refusal, setRefusal] = useState<Refusal | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [visas, setVisas] = useState<Record<number, string>>({})
  const [pollTick, setPollTick] = useState(0)
  const [announce, setAnnounce] = useState('')
  const [chatBusy, setChatBusy] = useState(false)
  // A new analysis or a loaded one starts a new conversation: the chat is mounted again
  const [chatKey, setChatKey] = useState(0)
  // Kept here so loading another analysis from the rail leaves the panel open
  const [chatOpen, setChatOpen] = useState(false)
  const savedInput = useRef<HTMLInputElement>(null)
  const previousStatus = useRef<View['status'] | null>(null)

  // First state: the API keeps the analysis, so a reload resumes where it was
  useEffect(() => {
    let cancelled = false
    getView()
      .then((next) => !cancelled && setView(next))
      .catch((error) => !cancelled && setProblem(messageOf(error)))
    return () => {
      cancelled = true
    }
  }, [pollTick])

  // Poll while the analysis runs
  useEffect(() => {
    if (view?.status !== 'en_cours') return
    let cancelled = false
    const timer = window.setTimeout(() => {
      getView()
        .then((next) => {
          if (cancelled) return
          setProblem(null)
          setView(next)
        })
        .catch((error) => {
          if (cancelled) return
          setProblem(messageOf(error))
          window.setTimeout(() => setPollTick((t) => t + 1), POLL_MS * 3)
        })
    }, POLL_MS)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [view])

  // Announce the end of an analysis to screen readers
  useEffect(() => {
    const status = view?.status ?? null
    if (previousStatus.current === 'en_cours' && status === 'terminee') {
      setAnnounce(view?.result?.error ? 'Analyse arrêtée.' : 'Analyse terminée.')
    }
    previousStatus.current = status
  }, [view])

  const running = view?.status === 'en_cours'
  const locked = running || busy || chatBusy
  const result = view?.result ?? null
  const hasChat = view !== null && !running && result !== null

  async function act(work: () => Promise<View>, onSuccess?: () => void): Promise<boolean> {
    setBusy(true)
    setProblem(null)
    try {
      setView(await work())
      onSuccess?.()
      return true
    } catch (error) {
      setProblem(messageOf(error))
      return false
    } finally {
      setBusy(false)
    }
  }

  async function launch() {
    if (!file) return
    const name = file.name
    setBusy(true)
    setProblem(null)
    setRefusal(null)
    try {
      setView(await startAnalysis(file))
      setVisas({})
      setChatKey((k) => k + 1)
      setChatOpen(false)   // the chat comes back with the results, closed
    } catch (error) {
      if (error instanceof ApiError && ['document_refuse', 'payload_too_large', 'unsupported_media_type',
        'invalid_request'].includes(error.code)) {
        setRefusal({ name, message: error.message })
        setFile(null)
      } else {
        setProblem(messageOf(error))
      }
    } finally {
      setBusy(false)
    }
  }

  const onDecide = (index: number, decision: 'approve' | 'reject') =>
    act(() => decide(index, decision), () => setVisas((v) => ({ ...v, [index]: timeNow() })))

  const newConversation = () => {
    setVisas({})
    setChatKey((k) => k + 1)
  }

  const onExample = () => act(loadExample, newConversation)

  return (
    <div className="app">
      <header className="masthead">
        <p className="brand">
          <span className="brand__name">Jarvis</span>
          <span className="brand__product">Analyse de bilan</span>
        </p>
        {running && <p className="masthead__state">Analyse en cours</p>}
        {!running && result?.saved && <p className="masthead__state masthead__state--saved">Analyse enregistrée</p>}
      </header>

      <div className={`layout${hasChat ? ' layout--with-chat' : ''}${hasChat && chatOpen ? ' layout--chat-open' : ''}`}>
        <aside className="rail" aria-label="Dossier et validation">
          <section className="rail__section" aria-labelledby="dossier-title">
            <h2 id="dossier-title" className="rail__title">Dossier</h2>
            <DropZone
              file={file}
              disabled={locked}
              onFile={(next) => {
                setFile(next)
                setRefusal(null)
              }}
              onRefuse={(message) => setRefusal({ name: 'dépôt', message })}
            />
            {refusal && (
              <div className="refusal" role="alert">
                <p className="refusal__title">
                  Fichier refusé : <span className="refusal__name">{refusal.name}</span>
                </p>
                <p>{refusal.message}</p>
                {result && <p className="small">Les résultats affichés restent ceux de l’analyse précédente.</p>}
              </div>
            )}
            <button type="button" className="button button--primary button--block" disabled={!file || locked}
              onClick={launch}>
              Lancer l’analyse
            </button>
          </section>

          {result && <Validation result={result} locked={locked} visas={visas} onDecide={onDecide} />}

          <section className="rail__section" aria-labelledby="saved-title">
            <h2 id="saved-title" className="rail__title">Analyse enregistrée</h2>
            <p className="muted small">Sans quota ni réseau : aucun appel au modèle.</p>
            <div className="stack">
              {(result || running) && (
                <button type="button" className="button button--block" disabled={locked} onClick={onExample}>
                  Essayer avec l’exemple fictif
                </button>
              )}
              <button type="button" className="button button--block" disabled={locked}
                onClick={() => savedInput.current?.click()}>
                Charger une analyse (JSON)
              </button>
              <input ref={savedInput} type="file" accept="application/json,.json" className="visually-hidden"
                tabIndex={-1}
                onChange={(event) => {
                  const chosen = event.target.files?.[0]
                  event.target.value = ''
                  if (chosen) void act(() => loadSaved(chosen), newConversation)
                }} />
              {result?.can_save && !running && (
                <a className="button button--block" href={SAVED_FILE_URL} download>
                  Enregistrer cette analyse (JSON)
                </a>
              )}
            </div>
          </section>
        </aside>

        <main className="main" id="contenu">
          {problem && (
            <div className="notice notice--error" role="alert">
              <p className="notice__title">Action impossible</p>
              <p>{problem}</p>
            </div>
          )}
          {view === null && !problem && <p className="muted">Connexion à l’API…</p>}
          {view && running && <Running view={view} />}
          {view && !running && result && (
            <Results view={view} result={result} canRetry={file !== null && !locked} onRetry={launch} />
          )}
          {view && !running && !result && <Empty busy={locked} onExample={onExample} />}
        </main>
        {/* Third column on a wide screen (the report narrows, nothing is covered), full screen otherwise */}
        {hasChat && (
          <Chat key={chatKey} disabled={running || busy} onBusy={setChatBusy}
            open={chatOpen} onOpenChange={setChatOpen} />
        )}
      </div>
      <p className="visually-hidden" aria-live="polite">{announce}</p>
    </div>
  )
}
