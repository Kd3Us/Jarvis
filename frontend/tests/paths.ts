// Folders the tests read. The tests run compiled from .test-build/tests, not from tests/:
// the frontend folder is found by walking up to its package.json, wherever the file runs from.

import { existsSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

function frontendRoot(): string {
  let dir = dirname(fileURLToPath(import.meta.url))
  for (;;) {
    const manifest = join(dir, 'package.json')
    if (existsSync(manifest) && JSON.parse(readFileSync(manifest, 'utf-8')).name === 'frontend') return dir
    const parent = dirname(dir)
    if (parent === dir) throw new Error('frontend/package.json introuvable au-dessus des tests')
    dir = parent
  }
}

export const FRONTEND = frontendRoot()
export const DIST = join(FRONTEND, 'dist')
export const SRC = join(FRONTEND, 'src')
// The CTR-02 example of the backend, read as is (never copied, never modified)
export const FIXTURE_V2 = join(FRONTEND, '..', 'jarvis_tests', 'fixtures', 'analysis_v2.json')

export function readFixtureV2(): unknown {
  return JSON.parse(readFileSync(FIXTURE_V2, 'utf-8'))
}
