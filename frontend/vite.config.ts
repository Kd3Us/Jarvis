import react from '@vitejs/plugin-react'
import { defineConfig, searchForWorkspaceRoot } from 'vite'
import type { ProxyOptions } from 'vite'

// The API listens on 127.0.0.1 only: never « localhost », which Node may resolve to ::1.
const proxy: Record<string, ProxyOptions> = {
  '/api': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
    // UX-08: when the API stops in the middle of a streamed answer, the proxy alone would keep the browser waiting
    // for ever. The connection of the browser is cut too, and the screen says what happened.
    configure: (server) => {
      server.on('proxyRes', (answer, _request, response) => {
        answer.on('close', () => {
          if (!answer.complete) response.destroy()
        })
      })
    },
  },
}

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy,
    // `npm run dev` with ?fixture=v2 reads the CTR-02 example of the backend (UX-01, dev/fixture.ts).
    // Setting `allow` replaces the default: the workspace root is kept, only the fixtures folder is added.
    fs: {
      allow: [searchForWorkspaceRoot(process.cwd()), '../jarvis_tests/fixtures'],
    },
  },
  preview: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy,
  },
})
