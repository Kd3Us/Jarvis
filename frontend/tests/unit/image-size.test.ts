// REV-02 (D62): the size of an image before it is sent. The drawing itself was tried by hand in a real browser.

import assert from 'node:assert/strict'
import { test } from 'node:test'
import { fittedSize, LONGEST_SIDE } from '../../src/image/size.ts'

test('the longest side of a photo becomes 2,048 px, with the same proportions', () => {
  assert.equal(LONGEST_SIDE, 2048)
  assert.deepEqual(fittedSize(4032, 3024), { width: 2048, height: 1536 })
  assert.deepEqual(fittedSize(3024, 4032), { width: 1536, height: 2048 })
  assert.deepEqual(fittedSize(8000, 8000), { width: 2048, height: 2048 })
})

test('an image that is small enough keeps its size: nothing is made larger', () => {
  assert.deepEqual(fittedSize(2048, 1000), { width: 2048, height: 1000 })
  assert.deepEqual(fittedSize(640, 480), { width: 640, height: 480 })
  assert.deepEqual(fittedSize(1, 1), { width: 1, height: 1 })
})

test('a very long image keeps at least one pixel', () => {
  assert.deepEqual(fittedSize(10_000, 2), { width: 2048, height: 1 })
})
