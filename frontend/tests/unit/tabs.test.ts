// UX-01: order of the tabs and keyboard moves (WAI-ARIA Tabs pattern, automatic activation).

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { DEFAULT_TAB, TAB_ORDER, nextTab } from '../../src/report/tabs.ts'

describe('tabs', () => {
  test('order: what goes wrong first, then what goes well, what to do, the dashboard, the final report', () => {
    assert.deepEqual(TAB_ORDER, ['bad', 'good', 'action', 'dashboard', 'report'])
  })

  test('the first tab opens by default', () => {
    assert.equal(DEFAULT_TAB, 'bad')
  })

  test('ArrowRight: next tab, wraps after the last', () => {
    assert.equal(nextTab('bad', 'ArrowRight'), 'good')
    assert.equal(nextTab('action', 'ArrowRight'), 'dashboard')
    assert.equal(nextTab('dashboard', 'ArrowRight'), 'report')
    assert.equal(nextTab('report', 'ArrowRight'), 'bad')
  })

  test('ArrowLeft: previous tab, wraps before the first', () => {
    assert.equal(nextTab('good', 'ArrowLeft'), 'bad')
    assert.equal(nextTab('bad', 'ArrowLeft'), 'report')
  })

  test('Home and End: first and last tab', () => {
    assert.equal(nextTab('action', 'Home'), 'bad')
    assert.equal(nextTab('good', 'End'), 'report')
  })

  test('any other key: no move (Tab leaves the tab list, Enter and Space do nothing more)', () => {
    for (const key of ['Tab', 'Enter', ' ', 'ArrowUp', 'ArrowDown', 'a']) {
      assert.equal(nextTab('good', key), null, key)
    }
  })
})
