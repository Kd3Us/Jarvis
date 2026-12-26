// UX-03: KaTeX (about 270 kB of JavaScript) is loaded only when a formula is shown. The production
// build keeps it out of the entry chunk and of the entry stylesheet. Run after the build, like
// no-fixture-in-build.test.ts (which checks that dist/ is newer than src/).

import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { DIST } from '../paths.ts'

const ASSETS = join(DIST, 'assets')
// Strings found in KaTeX's code and stylesheet, minified or not
const KATEX_JS = 'katex-mathml'
const KATEX_CSS = '.katex'

function entryFiles(): { js: string[]; css: string[] } {
  const html = readFileSync(join(DIST, 'index.html'), 'utf-8')
  const js = [...html.matchAll(/<script[^>]+src="\/assets\/([^"]+\.js)"/g)].map((m) => m[1])
  const css = [...html.matchAll(/<link[^>]+href="\/assets\/([^"]+\.css)"/g)].map((m) => m[1])
  return { js, css }
}

describe('KaTeX in the production build', () => {
  test('the entry chunk and the entry stylesheet do not contain KaTeX', () => {
    const { js, css } = entryFiles()
    assert.ok(js.length > 0, 'aucun script d’entrée dans dist/index.html')
    for (const file of js) assert.ok(!readFileSync(join(ASSETS, file), 'utf-8').includes(KATEX_JS), file)
    for (const file of css) assert.ok(!readFileSync(join(ASSETS, file), 'utf-8').includes(KATEX_CSS), file)
  })

  test('KaTeX is in a separate chunk, loaded on demand', () => {
    const { js } = entryFiles()
    const lazy = readdirSync(ASSETS)
      .filter((file) => file.endsWith('.js') && !js.includes(file))
      .filter((file) => readFileSync(join(ASSETS, file), 'utf-8').includes(KATEX_JS))
    assert.equal(lazy.length, 1, `chunks contenant KaTeX hors de l’entrée : ${lazy.join(', ') || 'aucun'}`)
  })
})
