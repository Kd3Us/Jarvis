// UX-04: the page of the PDF a figure comes from. The server gives the PDF of the analysis, in a copy where the cited
// line is highlighted when it is found; components/PageViewer.tsx shows it. No PDF library: the browser has a viewer.

import { createContext } from 'react'
import { ApiError } from './api'

export interface CitedLine {
  document: string
  page: number
  label: string
  value?: number   // the amount as printed: it is highlighted too. Absent when only the line is known
}

export type Highlight = 'value' | 'line' | 'none'

export interface OpenedPage {
  file: Blob
  highlight: Highlight
  view: string     // what follows « # » in the address of the PDF: the page, and the line in it
}

// null: this analysis has no PDF to open (loaded analysis, PDF forgotten), so the sources are plain texts
export const PageViewerContext = createContext<((line: CitedLine) => void) | null>(null)

async function refusal(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => null) as { error?: { code?: string; message?: string } } | null
  // No readable message: the proxy of Vite answers in plain text when the API is stopped
  return body?.error?.message
    ? new ApiError(response.status, body.error.code ?? 'unknown', body.error.message)
    : new ApiError(response.status, 'api_down', '')
}

export async function openPage({ document, page, label, value }: CitedLine): Promise<OpenedPage> {
  let response: Response
  try {
    response = await fetch('/api/analysis/document', {
      method: 'POST',
      headers: { 'X-Echo': '1', 'Content-Type': 'application/json' },
      body: JSON.stringify({ document, page, label, value }),
    })
  } catch {
    throw new ApiError(0, 'api_down', '')
  }
  if (!response.ok) throw await refusal(response)
  return {
    // The type is set here, whatever was received: an address « blob: » has the rights of this screen
    file: new Blob([await response.arrayBuffer()], { type: 'application/pdf' }),
    highlight: (response.headers.get('X-Echo-Highlight') ?? 'none') as Highlight,
    view: response.headers.get('X-Echo-View') ?? `page=${page}`,
  }
}
