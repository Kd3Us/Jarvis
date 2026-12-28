// UX-04: the text of a source. A line of the balance sheet opens the PDF at its page, when Echo still has the PDF.

import { useContext } from 'react'
import { PageViewerContext } from '../citedPage'
import { useT } from '../i18n/useT'
import type { SourceRef } from '../report/model'

export function SourceLink({ source, value, children }: { source: SourceRef; value?: number; children: string }) {
  const { t, lang } = useT()
  const open = useContext(PageViewerContext)
  if (!open || source.type !== 'balance_sheet') return children
  const { document, page, label } = source
  return (
    <button type="button" className="source-link" onClick={() => open({ document, page, label, value })}>
      <span className="visually-hidden" lang={lang}>{t.viewer.open} </span>
      {children}
    </button>
  )
}
