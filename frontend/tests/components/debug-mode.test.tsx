// D20: « Technical details » is for us (support, technical demo): it is on the screen only with ?debug=1 in the address.
// How long a voice answer took follows the same rule (D67): conversation.test.tsx.

import { render, screen } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import { Results } from '../../src/components/Results.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import { toReport } from '../../src/report/model.ts'
import { fixture } from './helpers.tsx'

afterEach(() => window.history.replaceState(null, '', '/'))

test.each([
  ['', false],
  ['?debug=1', true],
  ['?fixture=v2&debug=1', true],
  ['?debug=0', false],
  ['?debug=true', false],
  ['?debug=', false],
])('« Technical details » with the address « /%s »: %s', (search, shown) => {
  window.history.replaceState(null, '', `/${search}`)
  window.localStorage.setItem('echo.lang', 'fr')
  const result = fixture()
  const outcome = toReport(result)
  if (!outcome.ok) throw new Error(outcome.code)
  render(<LanguageProvider><Results report={outcome.report} result={result} tab="bad" onTab={() => {}} /></LanguageProvider>)
  expect(screen.getAllByRole('tab').length).toBeGreaterThan(1)   // the report itself is there
  expect(screen.queryByText(DICTIONARIES.fr.trace.title) !== null).toBe(shown)
  expect(document.querySelector('.trace') !== null).toBe(shown)
})
