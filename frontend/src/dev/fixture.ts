// Loads jarvis_tests/fixtures/analysis_v2.json when the address has « ?fixture=v2 », in a
// development build only (`npm run dev`). In a production build `import.meta.env.DEV` is the
// constant false: the branch, the flag reading and the fixture are removed from dist/
// (checked by tests/bundle/no-fixture-in-build.test.ts).

import { ApiError } from '../api'
import type { View } from '../types'
import { fixtureRequested, fixtureView } from './fixtureFlag'

export const FIXTURE_ERROR = 'fixture_invalid'

// null: no fixture asked (or a production build), the page asks the API as usual
export async function loadFixtureView(): Promise<View | null> {
  if (!import.meta.env.DEV) return null
  if (!fixtureRequested(window.location.search, import.meta.env.DEV)) return null
  try {
    // Read as text: the file is outside src/ (vite.config.ts allows its folder in dev)
    const { default: text } = await import('../../../jarvis_tests/fixtures/analysis_v2.json?raw')
    return fixtureView(JSON.parse(text))
  } catch (error) {
    // The screen shows a short text (errors.ts); the cause stays here, for the developer
    console.error('UX-01 fixture v2 :', error)
    throw new ApiError(0, FIXTURE_ERROR, error instanceof Error ? error.message : String(error))
  }
}
