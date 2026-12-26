// Component tests (UX-03, D27): React components rendered in jsdom, driven like a user
// (Testing Library). The pure modules stay under `node --test` (tsconfig.test.json, D26).
// Separate from vite.config.ts: the dev server and the build do not read this file.

import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    include: ['tests/components/**/*.test.tsx'],
    setupFiles: ['tests/components/setup.ts'],
    // No network, no real model: everything comes from the fixture or from the test itself
    restoreMocks: true,
  },
})
