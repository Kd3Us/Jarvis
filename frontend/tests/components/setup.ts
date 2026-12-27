// Run before every component test file (vitest.config.ts): each test starts from an empty page,
// in French (the default language), with nothing kept from the previous test.

import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach } from 'vitest'

beforeEach(() => {
  window.localStorage.clear()
})

afterEach(() => {
  cleanup()
  window.localStorage.clear()
})
