import { useEffect, useRef, useState } from 'react'
import { ApiError, decide, getView, loadSaved, startAnalysis } from './api'
import { SETUP_ERROR_MESSAGE } from './errors'
import { Chat } from './components/Chat'
import { Empty, EmptyHero } from './components/Empty'
import { Results, ResultsAlerts, ResultsHero } from './components/Results'
import { Running, RunningHero } from './components/Running'
import { Toolbar } from './components/Toolbar'
import { Validation } from './components/Validation'
import type { View } from './types'

const POLL_MS = 1000

type Refusal = { name: string; message: string }

function messageOf(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Une erreur inattendue est survenue. Rechargez la page.'
  // The server message names the .env file and the key: meant for the developer, not the client
  return error.code === 'setup_error' ? SETUP_ERROR_MESSAGE : error.message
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
  // Kept here so loading another analysis from the toolbar leaves the panel open
  const [chatOpen, setChatOpen] = useState(false)
  // « Nouveau bilan » : on revient à l'accueil. Le serveur garde l'analyse précédente,
  // on ne l'affiche simplement plus (un rechargement de la page la remontre).
  const [home, setHome] = useState(false)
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
  // À l'accueil, on fait comme s'il n'y avait pas encore de résultat
  const result = home ? null : (view?.result ?? null)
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
      setHome(false)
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
    setHome(false)   // une analyse chargée s'affiche, même depuis l'accueil
    setVisas({})
    setChatKey((k) => k + 1)
  }

  // Retour à l'accueil : PDF, messages et chat repartent de zéro
  const goHome = () => {
    setHome(true)
    setFile(null)
    setRefusal(null)
    setProblem(null)
    setChatOpen(false)
    window.scrollTo(0, 0)
  }

  // Welcome screen: the large drop zone of the page takes the PDF, the toolbar keeps « Charger »
  const welcome = view !== null && !running && result === null
  const onRefuse = (message: string) => setRefusal({ name: 'dépôt', message })
  const onFile = (next: File) => {
    setFile(next)
    setRefusal(null)
  }

  let hero
  if (view && running) hero = <RunningHero view={view} />
  else if (view && result) {
    hero = <ResultsHero view={view} result={result} />
  } else hero = <EmptyHero />

  return (
    // Sur tous les écrans, la page défile en entier, comme la maquette
    <div className="app">
      {/* 1. Halos décoratifs du fond */}
      <div className="ambient ambient--one" aria-hidden="true" />
      <div className="ambient ambient--two" aria-hidden="true" />
      <div className="workspace">
        <header className="band">
          <div className="bar">
            {/* 2. Logo + nom du produit */}
            <p className="brand">
              <span className="brand__mark" aria-hidden="true">
                <svg width="22" height="22" viewBox="0 0 24 24">
                  <path d="M7 5.5h10v8.25c0 3-1.75 4.75-4.75 4.75S7.5 17 7.5 14.5" fill="none"
                    stroke="currentColor" strokeLinecap="round" strokeWidth="2" />
                  <path d="M4.5 8h5M4.5 11h3" stroke="#8dd1b6" strokeLinecap="round" strokeWidth="1.5" />
                </svg>
              </span>
              <span className="brand__name">Jarvis</span>
              <span className="brand__product">Analyse de bilan</span>
            </p>
            <Toolbar
              file={file}
              locked={locked}
              showPdf={!welcome}
              canSave={!!result?.can_save && !running}
              showHome={result !== null && !running}
              onHome={goHome}
              onFile={onFile}
              onRefuse={onRefuse}
              onLaunch={launch}
              onPickSaved={() => savedInput.current?.click()}
            />
            <input ref={savedInput} type="file" accept="application/json,.json" className="visually-hidden"
              tabIndex={-1}
              onChange={(event) => {
                const chosen = event.target.files?.[0]
                event.target.value = ''
                if (chosen) void act(() => loadSaved(chosen), newConversation)
              }} />
          </div>
          {hero}
        </header>

        <main className="note" id="contenu">
          <div className="alerts">
            {problem && (
              <div className="notice notice--error" role="alert">
                <p className="notice__title">Action impossible</p>
                <p>{problem}</p>
              </div>
            )}
            {refusal && (
              <div className="notice notice--error" role="alert">
                <p className="notice__title">
                  Fichier refusé : <span className="notice__name">{refusal.name}</span>
                </p>
                <p>{refusal.message}</p>
                {result && <p className="small">Les résultats affichés restent ceux de l’analyse précédente.</p>}
              </div>
            )}
            {view && !running && result && (
              <ResultsAlerts view={view} result={result} canRetry={file !== null && !locked} onRetry={launch}
                onPickSaved={() => savedInput.current?.click()} />
            )}
          </div>
          {view === null && !problem && <p className="muted">Connexion à l’API…</p>}
          {view && running && <Running view={view} />}
          {view && !running && result && <Results result={result} />}
          {welcome && (
            <Empty file={file} busy={locked} onFile={onFile} onRefuse={onRefuse} onLaunch={launch} />
          )}

          {/* 3. Pied de page */}
          <footer className="footer">
            <p>© {new Date().getFullYear()} Jarvis</p>
            <p>Rien n’est exporté sans votre accord.</p>
          </footer>
        </main>

        {result && <Validation result={result} locked={locked} visas={visas} onDecide={onDecide} />}
      </div>

      {/* 4. Chat : bulle flottante en bas à droite, panneau flottant au-dessus */}
      {/* La bulle est toujours là, comme dans la maquette. Avant les résultats, le serveur répond
          « Lancez une analyse… ». La clé change quand les résultats arrivent : le chat est recréé
          et relit son état (il ne le lit qu'une fois, au montage). */}
      {/* Après « Nouveau bilan », pas de chat sur l'analyse qu'on vient de quitter */}
      {view !== null && !home && (
        <Chat key={hasChat ? `pret-${chatKey}` : 'attente'} disabled={running || busy} onBusy={setChatBusy}
          open={chatOpen} onOpenChange={setChatOpen} />
      )}
      <p className="visually-hidden" aria-live="polite">{announce}</p>
    </div>
  )
}
