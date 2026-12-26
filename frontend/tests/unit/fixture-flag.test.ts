// UX-01: the development flag that shows the v2 fixture without the backend.
// Both conditions are required: a development build AND « ?fixture=v2 » in the address.

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { fixtureRequested, fixtureView } from '../../src/dev/fixtureFlag.ts'
import { readFixtureV2 } from '../paths.ts'

describe('fixtureRequested', () => {
  test('development build and ?fixture=v2: yes', () => {
    assert.equal(fixtureRequested('?fixture=v2', true), true)
    assert.equal(fixtureRequested('?debug=1&fixture=v2', true), true)
  })

  test('production build: never, whatever the address', () => {
    assert.equal(fixtureRequested('?fixture=v2', false), false)
    assert.equal(fixtureRequested('?debug=1&fixture=v2', false), false)
  })

  test('development build without the parameter, or with another value: no', () => {
    for (const search of ['', '?debug=1', '?fixture=', '?fixture=1', '?fixture=v1', '?fixture=V2', '?fixtures=v2']) {
      assert.equal(fixtureRequested(search, true), false, search)
    }
  })
})

describe('fixtureView', () => {
  test('wraps the v2 result in a finished View, without progress', () => {
    const result = readFixtureV2()
    const view = fixtureView(result)
    assert.equal(view.status, 'terminee')
    assert.equal(view.elapsed_s, 0)
    assert.deepEqual(view.document, { name: 'bilan.pdf' })
    assert.deepEqual(view.progress, [])
    assert.equal(view.result, result)
  })

  test('refuses what is not a v2 result', () => {
    for (const raw of [null, {}, { contract_version: '1.0.0', findings: [] }, 'texte']) {
      assert.throws(() => fixtureView(raw), /fixture/i)
    }
  })
})
