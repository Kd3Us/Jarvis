// UX-01: the production build (`npm run build`, dist/) never contains the v2 fixture, nor the code
// that reads the « ?fixture=v2 » flag. Run after the build: CI builds first, then `npm test`.

import assert from 'node:assert/strict'
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { DIST, FIXTURE_V2, SRC } from '../paths.ts'

function filesUnder(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name)
    return entry.isDirectory() ? filesUnder(path) : [path]
  })
}

// Texts found only in the fixture (a fictitious customer, a v2 indicator id, the file name)
const FIXTURE_MARKERS = ['Restauval', 'benchmark.receivables_days_gap_vs_sector_median', 'analysis_v2']
// The reading of the flag, minified or not: .get("fixture"), .get('fixture'), .get(`fixture`)
const FLAG_READ = /\.get\(\s*["'`]fixture["'`]\s*\)/

describe('production build', () => {
  test('dist/ exists and is more recent than src/ (otherwise run `npm run build` first)', () => {
    const index = join(DIST, 'index.html')
    assert.ok(existsSync(index), 'dist/index.html absent : lancer `npm run build` avant `npm test`')
    const built = statSync(index).mtimeMs
    const stale = filesUnder(SRC).filter((file) => statSync(file).mtimeMs > built)
    assert.deepEqual(stale, [], 'src/ modifié après le build : relancer `npm run build`')
  })

  test('the markers are really in the fixture (the check below is not empty)', () => {
    const fixture = readFileSync(FIXTURE_V2, 'utf-8')
    for (const marker of FIXTURE_MARKERS.filter((m) => m !== 'analysis_v2')) {
      assert.ok(fixture.includes(marker), marker)
    }
  })

  test('no file of dist/ contains the fixture nor the reading of the flag', () => {
    const found: string[] = []
    for (const file of filesUnder(DIST)) {
      const text = readFileSync(file, 'latin1')
      for (const marker of FIXTURE_MARKERS) if (text.includes(marker)) found.push(`${file} : ${marker}`)
      if (FLAG_READ.test(text)) found.push(`${file} : lecture de ?fixture`)
    }
    assert.deepEqual(found, [])
  })
})
