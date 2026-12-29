import { useEffect, useRef, useState } from 'react'
import { ApiError, decide, getView, loadSaved, startAnalysis } from './api'
import { analysisHeaders } from './company'
import { pageError, UNEXPECTED_CODE } from './errors'
import { countdown, useMinutesLeft } from './expiry'
import { useT } from './i18n/useT'
import { Chat } from './components/Chat'
import { Empty, EmptyHero } from './components/Empty'
import { LanguageToggle } from './components/LanguageToggle'
import { ExpiredNotice } from './components/Privacy'
import { ExpiryWarning, SaveProject } from './components/ProjectFile'
import { Results, ResultsAlerts, ResultsHero } from './components/Results'
import { PageViewer } from './components/PageViewer'
import { Running, RunningHero } from './components/Running'
import { Toolbar } from './components/Toolbar'
import { Validation } from './components/Validation'
import { loadFixtureView } from './dev/fixture'
import { toReport } from './report/model'
import { questionText, suggestedQuestions } from './report/questions'
import { DEFAULT_TAB } from './report/tabs'
import type { TabId } from './report/tabs'
import type { View } from './types'

const POLL_MS = 1000
// QUA-05: the server deletes the analysis at `expires_at`. Asked again just after, then once a minute if it is late
const EXPIRY_MARGIN_MS = 1000
const EXPIRY_RETRY_MS = 60_000
const NOTHING: View = { status: 'vide', elapsed_s: 0, document: null, progress: [], result: null }

// Errors are kept as code + server message and turned into text at render time:
// switching the language translates an alert already on screen
type Problem = { code: string; message: string }

// `name: null`: refused by the drop zone itself (more than one file), `message: null`: its own text
type Refusal = { name: string | null; message: string | null }

type Announce = 'stopped' | 'done' | 'expired' | null

function problemOf(error: unknown): Problem {
  if (error instanceof ApiError) return { code: error.code, message: error.message }
  return { code: UNEXPECTED_CODE, message: '' }
}

function hourOf(moment: Date, locale: string): string {
  return moment.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })
}

export default function App() {
  const { t, lang } = useT()
  const [view, setView] = useState<View | null>(null)
  const [file, setFile] = useState<File | null>(null)
  // BEN-01: optional SIREN / SIRET and NAF code of the upload screen
  const [siren, setSiren] = useState('')
  const [naf, setNaf] = useState('')
  const [refusal, setRefusal] = useState<Refusal | null>(null)
  const [problem, setProblem] = useState<Problem | null>(null)
  const [busy, setBusy] = useState(false)
  const [visas, setVisas] = useState<Record<number, string>>({})
  const [pollTick, setPollTick] = useState(0)
  const [announce, setAnnounce] = useState<Announce>(null)
  const [chatBusy, setChatBusy] = useState(false)
  // A new analysis or a loaded one starts a new conversation: the chat is mounted again
  const [chatKey, setChatKey] = useState(0)
  // Kept here so loading another analysis from the toolbar leaves the panel open
  const [chatOpen, setChatOpen] = useState(false)
  // « New balance sheet »: back to the welcome screen. The server keeps the previous analysis,
  // it is simply no longer shown (reloading the page shows it again).
  const [home, setHome] = useState(false)
  // QUA-05: the analysis that was here has just been deleted
  const [expired, setExpired] = useState(false)
  // UX-06: the window that says what the file holds, before the download; and the hour of the warning already read
  const [saving, setSaving] = useState(false)
  const [understood, setUnderstood] = useState<string | null>(null)
  // Development only (?fixture=v2, dev/fixture.ts): the v2 fixture is shown without the API,
  // every action is locked. Always false in a production build.
  const [fixtureMode, setFixtureMode] = useState(false)
  // The open tab of the report; back to the first one for each new analysis
  const [tab, setTab] = useState<TabId>(DEFAULT_TAB)
  const savedInput = useRef<HTMLInputElement>(null)
  const previousStatus = useRef<View['status'] | null>(null)

  // First state: the API keeps the analysis, so a reload resumes where it was
  useEffect(() => {
    let cancelled = false
    const first = async (): Promise<View> => {
      const demo = await loadFixtureView()   // null unless « npm run dev » and ?fixture=v2
      if (demo) {
        setFixtureMode(true)
        return demo
      }
      return getView()
    }
    first()
      .then((next) => !cancelled && setView(next))
      .catch((error) => !cancelled && setProblem(problemOf(error)))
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
          setProblem(problemOf(error))
          window.setTimeout(() => setPollTick((t) => t + 1), POLL_MS * 3)
        })
    }, POLL_MS)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [view])

  // QUA-05: the screen forgets the analysis at the same time as the server, also when the server is stopped
  useEffect(() => {
    if (view?.status !== 'terminee' || !view.expires_at) return
    const left = countdown(Date.parse(view.expires_at) + EXPIRY_MARGIN_MS)
    const allowed = left()
    let cancelled = false
    let timer = 0
    const ask = () => {
      getView().catch(() => NOTHING).then((next) => {
        if (cancelled) return
        setView(next)
        // Same analysis, the server is late: asked again in a minute
        if (next.status === 'terminee' && Date.parse(next.expires_at ?? '') <= Date.now()) return
        setExpired(next.status === 'vide')
        if (next.status === 'vide') setAnnounce('expired')
        if (!home) {   // on the welcome screen, they are for the next analysis
          setFile(null)
          setSiren('')
          setNaf('')
        }
        setVisas({})
        setHome(false)
        setSaving(false)
        setChatOpen(false)
        setChatKey((k) => k + 1)
        setPollTick((n) => n + 1)   // one more render: React lets go of the previous result
      })
    }
    // Steps of a minute, compared with the date: a long timer can stop while the computer sleeps, and one of more than
    // 24.8 days fires at once
    const step = () => {
      if (left() <= 0) ask()
      else timer = window.setTimeout(step, Math.min(left(), EXPIRY_RETRY_MS))
    }
    timer = window.setTimeout(step, allowed > 0 ? Math.min(allowed, EXPIRY_RETRY_MS) : EXPIRY_RETRY_MS)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [view, home])

  // Announce the end of an analysis to screen readers
  useEffect(() => {
    const status = view?.status ?? null
    if (previousStatus.current === 'en_cours' && status === 'terminee') {
      setAnnounce(view?.result?.error ? 'stopped' : 'done')
    }
    previousStatus.current = status
  }, [view])

  // UX-06: null before the last hour
  const minutesLeft = useMinutesLeft(view?.status === 'terminee' ? view.expires_at ?? null : null)

  const running = view?.status === 'en_cours'
  const locked = running || busy || chatBusy || fixtureMode
  // On the welcome screen, act as if there were no result yet
  const result = home ? null : (view?.result ?? null)
  // v2 or v1 (API, INT-01) read into one display model; an unknown shape is an alert, not a crash
  const outcome = result ? toReport(result) : null
  const report = outcome?.ok ? outcome.report : null
  const unknownFormat = outcome !== null && !outcome.ok
  const hasChat = view !== null && !running && report !== null
  const canSave = !!report?.canSave && !running && !fixtureMode
  const deletionHour = view?.expires_at ? hourOf(new Date(view.expires_at), t.locale) : ''
  const lastHour = report !== null && !running && minutesLeft !== null

  async function act(work: () => Promise<View>, onSuccess?: () => void): Promise<boolean> {
    setBusy(true)
    setProblem(null)
    try {
      setView(await work())
      onSuccess?.()
      return true
    } catch (error) {
      setProblem(problemOf(error))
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
      setView(await startAnalysis(file, analysisHeaders(siren, naf)))
      setExpired(false)
      setAnnounce(null)
      setHome(false)
      setVisas({})
      setTab(DEFAULT_TAB)
      setChatKey((k) => k + 1)
      setChatOpen(false)   // the chat comes back with the results, closed
    } catch (error) {
      if (error instanceof ApiError && ['document_refuse', 'payload_too_large', 'unsupported_media_type',
        'invalid_request'].includes(error.code)) {
        setRefusal({ name, message: error.message })
        setFile(null)
      } else {
        setProblem(problemOf(error))
      }
    } finally {
      setBusy(false)
    }
  }

  const onDecide = (index: number, decision: 'approve' | 'reject') =>
    act(() => decide(index, decision), () => setVisas((v) => ({ ...v, [index]: hourOf(new Date(), t.locale) })))

  const newConversation = () => {
    setExpired(false)
    setAnnounce(null)
    setHome(false)   // a loaded analysis is shown, even from the welcome screen
    setVisas({})
    setTab(DEFAULT_TAB)
    setChatKey((k) => k + 1)
  }

  // Back to the welcome screen: PDF, messages and chat start from scratch
  const goHome = () => {
    setHome(true)
    setFile(null)
    setRefusal(null)
    setProblem(null)
    setChatOpen(false)
    window.scrollTo(0, 0)
  }

  // Welcome screen: the large drop zone of the page takes the PDF, the toolbar keeps « Load »
  const welcome = view !== null && !running && result === null
  // The drop zone refuses only a drop of several files: its text is shown in the current language
  const onRefuse = () => setRefusal({ name: null, message: null })
  const onFile = (next: File) => {
    setFile(next)
    setRefusal(null)
  }

  const problemText = problem ? pageError(problem.code, problem.message, t) : null

  let hero
  if (view && running) hero = <RunningHero view={view} />
  else if (view && report) {
    hero = <ResultsHero view={view} report={report} onTab={setTab} />
  } else hero = <EmptyHero />

  return (
    // On every screen, the whole page scrolls, like the mock-up
    <div className="app">
      {/* 1. Decorative background halos */}
      <div className="ambient ambient--one" aria-hidden="true" />
      <div className="ambient ambient--two" aria-hidden="true" />
      <div className="workspace">
        {lastHour && view?.expires_at !== understood && (
          <ExpiryWarning hour={deletionHour} minutes={minutesLeft} saved={report.saved} canSave={canSave} saveLocked={busy}
            canReport={report.reportAvailable || report.pending.some((action) => action.status === 'en attente')}
            onSave={() => setSaving(true)}
            onUnderstood={() => {
              setUnderstood(view?.expires_at ?? null)
              document.getElementById('contenu')?.focus({ preventScroll: true })   // its button goes away
            }} />
        )}
        <header className="band">
          <div className="bar">
            {/* 2. Logo + product name */}
            <p className="brand">
              <span className="brand__mark" aria-hidden="true">
                <svg width="22" height="22" viewBox="0 0 24 24">
                  <path d="M7 5.5h10v8.25c0 3-1.75 4.75-4.75 4.75S7.5 17 7.5 14.5" fill="none"
                    stroke="currentColor" strokeLinecap="round" strokeWidth="2" />
                  <path d="M4.5 8h5M4.5 11h3" stroke="#8dd1b6" strokeLinecap="round" strokeWidth="1.5" />
                </svg>
              </span>
              <span className="brand__name">Echo</span>
              <span className="brand__product">{t.app.product}</span>
            </p>
            <Toolbar
              file={file}
              locked={locked}
              showPdf={!welcome}
              canSave={canSave}
              saveLocked={busy}   // not during an answer of the chat: the last hour does not wait for it
              showHome={result !== null && !running}
              onHome={goHome}
              onFile={onFile}
              onRefuse={onRefuse}
              onLaunch={launch}
              onPickSaved={() => savedInput.current?.click()}
              onSave={() => setSaving(true)}
            />
            {/* 3. FR / EN switch: never locked, it changes no data */}
            <LanguageToggle />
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

        <main className="note" id="contenu" tabIndex={-1}>
          <div className="alerts">
            {fixtureMode && (
              <div className="notice notice--warning" role="status">
                <p className="notice__title">{t.app.fixtureTitle}</p>
                <p>{t.app.fixtureText}</p>
              </div>
            )}
            {expired && <ExpiredNotice />}
            {unknownFormat && (
              <div className="notice notice--error" role="alert">
                <p className="notice__title">{t.app.problemTitle}</p>
                <p>{t.errors.unknownFormat}</p>
              </div>
            )}
            {problemText && (
              <div className="notice notice--error" role="alert">
                <p className="notice__title">{t.app.problemTitle}</p>
                <p lang={problemText.fromServer ? 'fr' : undefined}>{problemText.message}</p>
              </div>
            )}
            {refusal && (
              <div className="notice notice--error" role="alert">
                <p className="notice__title">
                  {t.app.refusedTitle}{' '}
                  <span className="notice__name">{refusal.name ?? t.app.dropName}</span>
                </p>
                {refusal.message === null ? <p>{t.drop.oneFile}</p> : <p lang="fr">{refusal.message}</p>}
                {result && <p className="small">{t.app.previousResults}</p>}
              </div>
            )}
            {view && !running && report && (
              <ResultsAlerts view={view} report={report} canRetry={file !== null && !locked} onRetry={launch}
                onPickSaved={() => savedInput.current?.click()} />
            )}
          </div>
          {view === null && !problem && <p className="muted">{t.app.connecting}</p>}
          {view && running && <Running view={view} />}
          {view && !running && result && report && (
            <PageViewer available={view.document?.viewable === true}>
              <Results report={report} result={result} tab={tab} onTab={setTab} />
            </PageViewer>
          )}
          {welcome && (
            <Empty file={file} busy={locked} onFile={onFile} onRefuse={onRefuse} onLaunch={launch}
              siren={siren} naf={naf} onSiren={setSiren} onNaf={setNaf} />
          )}

          {/* 4. Footer */}
          <footer className="footer">
            <p>© {new Date().getFullYear()} Echo</p>
            <p>{t.app.footerNote}</p>
          </footer>
        </main>

        {report && (
          <Validation pending={report.pending} reportAvailable={report.reportAvailable} locked={locked}
            visas={visas} onDecide={onDecide} />
        )}
      </div>

      {/* 5. Chat: floating bubble at the bottom right, floating panel above it */}
      {/* The bubble is always there, like in the mock-up. Before the results, the server answers
          that an analysis must be started first. The key changes when the results arrive: the chat
          is created again and reads its state again (it reads it only once, on mount). */}
      {/* After « New balance sheet », no chat about the analysis that was just left */}
      {/* No chat on the development fixture: there is no analysis on the server to talk about */}
      {view !== null && !home && !fixtureMode && (
        <Chat key={hasChat ? `pret-${chatKey}` : 'attente'} disabled={running || busy} onBusy={setChatBusy}
          open={chatOpen} onOpenChange={setChatOpen}
          questions={report ? suggestedQuestions(report).map((question) => questionText(question, t, lang)) : []} />
      )}
      {saving && canSave && <SaveProject answering={chatBusy} onClose={() => setSaving(false)} />}
      <p className="visually-hidden" aria-live="polite">
        {/* The last hour is said once: the minutes that go by are only on the screen */}
        {announce === 'expired' ? t.privacy.expiredTitle : lastHour ? t.expiry.announce(deletionHour)
          : announce === 'stopped' ? t.app.announceStopped : announce === 'done' ? t.app.announceDone : ''}
      </p>
    </div>
  )
}
