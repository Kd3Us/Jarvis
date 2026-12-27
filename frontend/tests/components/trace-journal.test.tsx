// QUA-01 Execution journal in « Technical details » (?debug=1): every step shows its attempt and its
// error code next to the summarized arguments. A step without these fields (v2 fixture, older API)
// shows « — ». Written before the implementation (D13).

import { render, within } from '@testing-library/react'
import { describe, expect, test } from 'vitest'
import { Trace } from '../../src/components/Trace.tsx'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import type { TraceStep } from '../../src/types.ts'
import { norm } from './helpers.tsx'

const STEPS = [
  { number: 1, agent: 'bilan', event: 'ok', tool: 'lire_document',
    arguments: '{"nom": "masqué (9 caractères)", "partie": 2}', duration_ms: 3, attempt: 1, error_code: null },
  { number: 2, agent: 'bilan', event: 'erreur', tool: 'calculer',
    arguments: '{"formule": "masqué (5 caractères)"}', duration_ms: 0, attempt: 1, error_code: 'TOOL_EXCEPTION' },
  { number: 3, agent: 'bilan', event: 'ok', tool: 'calculer',
    arguments: '{"formule": "masqué (7 caractères)"}', duration_ms: 1, attempt: 2, error_code: null },
  { number: 4, agent: 'interne', event: 'erreur', tool: 'inconnu',
    arguments: '{"arguments_non_prevus": 1}', duration_ms: 0, attempt: 1, error_code: 'TOOL_UNKNOWN' },
]

// The shape of a step before QUA-01 (still the one of the v2 fixture)
const OLD_STEP = { number: 1, agent: 'bilan', event: 'erreur', tool: 'lire_document',
  arguments: '{"nom": "masqué (9 caractères)"}', duration_ms: 2 }

function showTrace(steps: unknown[], lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  const view = render(
    <LanguageProvider>
      <Trace result={{ trace: steps as TraceStep[], trace_problems: [], llm_calls: 2, total_tokens: 300 }} />
    </LanguageProvider>,
  )
  const table = view.container.querySelector('table.trace__table') as HTMLElement
  if (!table) throw new Error('tableau de la trace absent')
  return table
}

function headers(table: HTMLElement): string[] {
  return within(table).getAllByRole('columnheader').map((cell) => norm(cell.textContent))
}

function rows(table: HTMLElement): string[][] {
  return within(table).getAllByRole('row').slice(1)
    .map((row) => Array.from(row.querySelectorAll('td')).map((cell) => norm(cell.textContent)))
}

describe('trace journal', () => {
  test('French columns: attempt and error code after the parameters', () => {
    expect(headers(showTrace(STEPS))).toEqual(
      ['N°', 'Agent', 'Outil', 'Événement', 'Paramètres', 'Tentative', 'Code erreur', 'Durée'])
  })

  test('English columns', () => {
    expect(headers(showTrace(STEPS, 'en'))).toEqual(
      ['No.', 'Agent', 'Tool', 'Event', 'Parameters', 'Attempt', 'Error code', 'Duration'])
  })

  test('each row shows the summarized arguments, its attempt and its error code', () => {
    expect(rows(showTrace(STEPS))).toEqual([
      ['1', 'bilan', 'lire_document', 'ok', 'nom : masqué (9 caractères) ; partie : 2', '1', '—', '3 ms'],
      ['2', 'bilan', 'calculer', 'erreur', 'formule : masqué (5 caractères)', '1', 'TOOL_EXCEPTION', '0 ms'],
      ['3', 'bilan', 'calculer', 'ok', 'formule : masqué (7 caractères)', '2', '—', '1 ms'],
      ['4', 'interne', 'inconnu', 'erreur', 'arguments_non_prevus : 1', '1', 'TOOL_UNKNOWN', '0 ms'],
    ])
  })

  test('the error code is in a monospace cell, as the tool name', () => {
    const table = showTrace(STEPS)
    const cell = within(table).getByText('TOOL_EXCEPTION')
    expect(cell.closest('td')?.classList.contains('mono')).toBe(true)
  })

  test('a step without attempt nor error code (older shape) shows dashes, never a crash', () => {
    expect(rows(showTrace([OLD_STEP]))).toEqual([
      ['1', 'bilan', 'lire_document', 'erreur', 'nom : masqué (9 caractères)', '—', '—', '2 ms'],
    ])
  })
})
