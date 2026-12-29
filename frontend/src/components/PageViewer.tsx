// UX-04: the PDF of the analysis over the report, opened at the page a figure comes from. A native modal <dialog>: the
// browser keeps the focus inside, Escape closes it, and the focus goes back to the source that was clicked.

import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { ApiError } from '../api'
import { PageViewerContext, openPage } from '../citedPage'
import type { CitedLine, Highlight } from '../citedPage'
import { UNEXPECTED_CODE, pageError } from '../errors'
import { useT } from '../i18n/useT'
import '../styles/viewer.css'

export function PageViewer({ available, children }: { available: boolean; children: ReactNode }) {
  const [line, setLine] = useState<CitedLine | null>(null)
  return (
    <PageViewerContext value={available ? setLine : null}>
      {children}
      {line && <PageDialog line={line} onClose={() => setLine(null)} />}
    </PageViewerContext>
  )
}

function PageDialog({ line, onClose }: { line: CitedLine; onClose: () => void }) {
  const { t } = useT()
  const words = t.viewer
  const dialog = useRef<HTMLDialogElement>(null)
  const [opened, setOpened] = useState<{ address: string; highlight: Highlight } | null>(null)
  const [problem, setProblem] = useState<{ code: string; message: string } | null>(null)

  useLayoutEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()      // before the element leaves the page: the focus goes back
  }, [])

  useEffect(() => {
    let closed = false
    let address: string | null = null
    openPage(line).then(({ file, highlight, view }) => {
      if (closed) return
      address = URL.createObjectURL(file)
      setOpened({ address: `${address}#${view}`, highlight })
    }).catch((error: unknown) => {
      if (closed) return
      setProblem(error instanceof ApiError ? { code: error.code, message: error.message } : { code: UNEXPECTED_CODE, message: '' })
    })
    return () => {
      closed = true
      if (address) URL.revokeObjectURL(address)
    }
  }, [line])

  const title = words.title(line.document, line.page)
  const reason = problem && (problem.code === 'document_unavailable'
    ? { message: words.unavailable(line.page, line.label), fromServer: false }
    : pageError(problem.code, problem.message, t))
  return (
    <dialog ref={dialog} className="viewer" aria-labelledby="viewer-title"
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      onClick={(event) => {
        // Beside the sheet. The second click of a double click on a source is not one: the window has just opened under it
        if (event.target === event.currentTarget && event.detail < 2) onClose()
      }}>
      <div className="viewer__sheet">
        <header className="viewer__head">
          <div>
            <h2 id="viewer-title" className="viewer__title">{title}</h2>
            <p className="viewer__line" role="status">
              {opened ? words.highlighted[opened.highlight](line.label) : !reason && words.loading}
            </p>
            {opened && opened.highlight !== 'none' && <p className="muted small">{words.copy}</p>}
          </div>
          <div className="viewer__actions">
            {opened && navigator.pdfViewerEnabled !== false && (
              <a className="button" href={opened.address} target="_blank" rel="noopener">{words.newTab}</a>
            )}
            <button type="button" className="button" onClick={onClose}>{words.close}</button>
          </div>
        </header>
        {reason && <p className="viewer__problem" role="alert" lang={reason.fromServer ? 'fr' : undefined}>{reason.message}</p>}
        {opened && (navigator.pdfViewerEnabled === false ? (
          <div className="viewer__problem">
            <p>{words.noViewer}</p>
            <a className="button button--primary" href={opened.address} target="_blank" rel="noopener">{words.openPdf}</a>
          </div>
        ) : <iframe className="viewer__frame" src={opened.address} title={title} />)}
      </div>
    </dialog>
  )
}
