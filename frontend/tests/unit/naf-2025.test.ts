// BEN-06: the screen recognises a code of the NAF 2025 by its letter. The activity that the user picks for it stays with it:
// the report has to name both.

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { analysisHeaders } from '../../src/company.ts'
import { naf2025Code, pick, pickedCode, shownNaf } from '../../src/naf2025.ts'

describe('naf2025Code', () => {
  test('a complete code of the NAF 2025, spaces and case cleaned', () => {
    assert.equal(naf2025Code('46.39Y'), '46.39Y')
    assert.equal(naf2025Code(' 47.92j '), '47.92J')
    for (const letter of 'GHJKLY') assert.equal(naf2025Code(`10.10${letter}`), `10.10${letter}`)
  })

  test('a code of the NAF rév. 2, or an incomplete one: null', () => {
    for (const raw of ['', '46.39', '46.39B', '53.10Z', '46.39YY', ...[...'ABCDEFZ'].map((letter) => `10.10${letter}`)]) {
      assert.equal(naf2025Code(raw), null, raw)
    }
  })
})

describe('the activity picked for a code of the NAF 2025', () => {
  const kept = pick('47.24Y', '47.81Z')

  test('both codes are kept, the field shows the one that is compared', () => {
    assert.equal(kept, '47.24Y>47.81Z')
    assert.deepEqual([naf2025Code(kept), pickedCode(kept), shownNaf(kept)], ['47.24Y', '47.81Z', '47.81Z'])
  })

  test('both codes are sent to the server', () => {
    assert.deepEqual(analysisHeaders('', kept), { 'X-Echo-Naf': '47.24Y>47.81Z' })
  })

  test('a typed text has no picked activity, and is shown as it is', () => {
    for (const raw of ['', '47.2', '47.81Z', ' 46.39y']) {
      assert.deepEqual([pickedCode(raw), shownNaf(raw)], [null, raw])
    }
  })
})
