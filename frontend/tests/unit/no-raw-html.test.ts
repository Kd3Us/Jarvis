// frontend/README.md rule, kept by UX-03: text from the model, the PDF or a saved file is rendered
// as plain text only. No component injects an HTML string, KaTeX included (it builds DOM nodes).

import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { SRC } from '../paths.ts'

function sourceFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name)
    if (entry.isDirectory()) return sourceFiles(path)
    return /\.(ts|tsx)$/.test(entry.name) ? [path] : []
  })
}

const FORBIDDEN = [/dangerouslySetInnerHTML/, /\.innerHTML\s*=/, /\.outerHTML\s*=/, /insertAdjacentHTML/, /renderToString\s*\(/]

describe('no HTML string injected in src/', () => {
  test('no dangerouslySetInnerHTML, innerHTML, outerHTML, insertAdjacentHTML nor katex.renderToString', () => {
    const found: string[] = []
    for (const file of sourceFiles(SRC)) {
      const text = readFileSync(file, 'utf-8')
      for (const pattern of FORBIDDEN) if (pattern.test(text)) found.push(`${file} : ${pattern}`)
    }
    assert.deepEqual(found, [])
  })
})
