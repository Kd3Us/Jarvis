// REV-02: before a question about an image is sent, the screen says that the image goes to an outside service. This
// sentence takes room: no window is so short that it may be hidden.

import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { SRC } from '../paths.ts'

const css = readFileSync(join(SRC, 'components/image-question.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')

test('the sentence on the outside service is hidden on no window', () => {
  const hidden = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)]
    .filter(([, , body]) => /display\s*:\s*none|visibility\s*:\s*hidden/.test(body))
    .flatMap(([, selectors]) => selectors.split(/,(?![^(]*\))/).map((selector) => selector.trim()))
  assert.ok(hidden.includes('.image-question__attached img'))   // the picture may go, not what is said of it
  for (const selector of hidden) assert.doesNotMatch(selector, /\.muted|image-question__text|image-question__attached$/)
})
