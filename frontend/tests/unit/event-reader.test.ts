// UX-08: the events of a streamed answer, read from pieces of text cut anywhere (docs/API_CONTRACT.md).
// Pure function of src/chatStream.ts. Written before the implementation (D13).

import assert from 'node:assert/strict'
import { test } from 'node:test'
import { eventReader, withoutOpenFigure } from '../../src/eventReader.ts'
import type { ServerEvent } from '../../src/eventReader.ts'

function read(...pieces: string[]): ServerEvent[] {
  const events: ServerEvent[] = []
  const push = eventReader((event) => events.push(event))
  for (const piece of pieces) push(piece)
  return events
}

const TEXT = 'event: delta\ndata: {"text":"La marge "}\n\n: keep-alive\n\nevent: done\ndata: {"a":1}\n\n'
const EVENTS = [{ name: 'delta', data: '{"text":"La marge "}' }, { name: 'done', data: '{"a":1}' }]

test('whole events, comments left out', () => {
  assert.deepEqual(read(TEXT), EVENTS)
})

test('the same events wherever the network cuts the text', () => {
  for (let cut = 1; cut < TEXT.length; cut += 1) {
    assert.deepEqual(read(TEXT.slice(0, cut), TEXT.slice(cut)), EVENTS, `cut at ${cut}`)
  }
  assert.deepEqual(read(...TEXT), EVENTS)
})

test('the line ends of a proxy (CR LF) change nothing', () => {
  assert.deepEqual(read(TEXT.replaceAll('\n', '\r\n')), EVENTS)
  assert.deepEqual(read(...TEXT.replaceAll('\n', '\r\n')), EVENTS)
})

test('a figure is shown once it is complete', () => {
  assert.equal(withoutOpenFigure('Le CA est de 7 200'), 'Le CA est de ')
  assert.equal(withoutOpenFigure('Le CA est de 7 200 000'), 'Le CA est de ')
  assert.equal(withoutOpenFigure('Le CA est de 7 200 000 €'), 'Le CA est de 7 200 000 €')
  assert.equal(withoutOpenFigure('Une baisse de -3,4'), 'Une baisse de ')
  assert.equal(withoutOpenFigure('Une marge de 20,00 %, puis'), 'Une marge de 20,00 %, puis')
  assert.equal(withoutOpenFigure('sans chiffre. '), 'sans chiffre. ')
})

test('an event that is not finished is not given', () => {
  assert.deepEqual(read('event: delta\ndata: {"text":"La mar'), [])
  assert.deepEqual(read('event: delta\ndata: {"text":"La"}\n'), [])
})
