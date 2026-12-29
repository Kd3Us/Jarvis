// UX-06: the file that keeps an analysis (UX-05, docs/schemas/echo_project.md) and the warning one hour before Echo deletes its
// own copy. Nothing is downloaded without a click, after the window has said what the file holds.

import { useLayoutEffect, useRef, useState } from 'react'
import { ApiError, exportProject } from '../api'
import { UNEXPECTED_CODE, pageError } from '../errors'
import { useT } from '../i18n/useT'
import './project-file.css'

const READING_MS = 60_000   // the browser may still be writing the file

// The day and the hour tell two files apart, and the window names the right one
function nameNow(): string {
  const now = new Date()
  const two = (number: number) => String(number).padStart(2, '0')
  return `projet_echo_${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}_${two(now.getHours())}h${two(now.getMinutes())}.json`
}

function giveToBrowser(file: Blob, name: string) {
  const address = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = address
  link.download = name
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(address), READING_MS)
}

export function SaveProject({ answering, onClose }: { answering: boolean; onClose: () => void }) {
  const { t } = useT()
  const words = t.project
  const dialog = useRef<HTMLDialogElement>(null)
  const title = useRef<HTMLHeadingElement>(null)
  const left = useRef(false)
  const [preparing, setPreparing] = useState(false)
  const [given, setGiven] = useState<string | null>(null)
  const [problem, setProblem] = useState<{ code: string; message: string } | null>(null)

  useLayoutEffect(() => {
    const element = dialog.current
    element?.showModal()
    title.current?.focus()   // else the first button, and a small screen would open on the bottom of the window
    return () => element?.close()      // before the element leaves the page: the focus goes back
  }, [])

  // The user changed his mind. When the window goes away with the analysis, he still gets the file he asked for
  function leave() {
    left.current = true
    onClose()
  }

  async function download() {
    if (preparing) return
    setPreparing(true)
    setProblem(null)
    setGiven(null)
    try {
      const file = await exportProject()
      if (left.current) return
      const name = nameNow()
      giveToBrowser(file, name)
      setGiven(name)
    } catch (error) {
      setProblem(error instanceof ApiError ? { code: error.code, message: error.message } : { code: UNEXPECTED_CODE, message: '' })
    } finally {
      setPreparing(false)
    }
  }

  const reason = problem && pageError(problem.code, problem.message, t)
  return (
    <dialog ref={dialog} className="keep" aria-labelledby="keep-title"
      onCancel={(event) => {
        event.preventDefault()
        leave()
      }}>
      <h2 ref={title} id="keep-title" className="keep__title" tabIndex={-1}>{words.title}</h2>
      <p>{words.intro}</p>
      <div className="keep__lists">
        <section>
          <h3 id="keep-inside" className="keep__subtitle">{words.inside}</h3>
          <ul aria-labelledby="keep-inside">{words.insidePoints.map((point) => <li key={point}>{point}</li>)}</ul>
        </section>
        <section>
          <h3 id="keep-outside" className="keep__subtitle">{words.outside}</h3>
          <ul aria-labelledby="keep-outside">{words.outsidePoints.map((point) => <li key={point}>{point}</li>)}</ul>
        </section>
      </div>
      {answering && <p>{words.answering}</p>}
      <p className="notice notice--warning">{words.unprotected}</p>
      {reason && <p className="notice notice--error" role="alert" lang={reason.fromServer ? 'fr' : undefined}>{reason.message}</p>}
      <div className="notice__actions">
        {/* Never disabled: the focus would leave it. The second click of a double click asks for nothing */}
        <button type="button" className="button button--primary" aria-disabled={preparing}
          onClick={(event) => {
            if (event.detail < 2) void download()
          }}>
          {preparing ? words.preparing : words.download}
        </button>
        <button type="button" className="button" onClick={leave}>{words.close}</button>
        <p className="keep__done" role="status">{given && words.done(given)}</p>
      </div>
    </dialog>
  )
}

interface WarningProps {
  hour: string
  minutes: number
  saved: boolean       // loaded from a file: Echo has neither its PDF nor its text
  canSave: boolean
  canReport: boolean   // an analysis that is not complete may still have a report
  saveLocked: boolean
  onSave: () => void
  onUnderstood: () => void
}

// Above the page, and it stays there: the findings are read far from the top. Not a live region, because the minutes change:
// App.tsx announces it once
export function ExpiryWarning({ hour, minutes, saved, canSave, canReport, saveLocked, onSave, onUnderstood }: WarningProps) {
  const { t } = useT()
  const words = t.expiry
  return (
    <section className="expiry" aria-label={words.label}>
      <div className="expiry__words">
        <p className="expiry__title">{words.title(hour, words.left(minutes))}</p>
        <p>{saved ? words.deletedSaved : words.deleted} {words.kept}</p>
        {!canSave && <p>{words.partial} {canReport && words.partialReport}</p>}
      </div>
      <div className="expiry__actions">
        {canSave && <button type="button" className="button" disabled={saveLocked} onClick={onSave}>{t.toolbar.save}</button>}
        <button type="button" className="button" onClick={onUnderstood}>{words.understood}</button>
      </div>
    </section>
  )
}
