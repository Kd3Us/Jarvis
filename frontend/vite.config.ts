import react from '@vitejs/plugin-react'
import { defineConfig, searchForWorkspaceRoot } from 'vite'

// The API listens on 127.0.0.1 only: never « localhost », which Node may resolve to ::1.
const proxy = {
  '/api': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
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
