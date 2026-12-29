// VOI-05: an answer is read part by part, so that the first sound comes early and « stop » costs little.
// Pure functions of src/voice/speechParts.ts. Written before the implementation (D13).

import assert from 'node:assert/strict'
import { test } from 'node:test'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import { FIRST_PART_CHARS, MAX_SPEAK_CHARS, PART_CHARS, speechParts, speechProblem } from '../../src/voice/speechParts.ts'

const words = (text: string) => text.split(/\s+/).filter(Boolean).join(' ')

const ANSWER = [
  '## Ce qui va mal',
  'La marge brute est de 20,00 % cette année, contre 25,00 % l’an dernier. Les clients paient en 80,54 jours.',
  '- Revoir les remises.',
  '- Relancer les clients en retard.',
  'Le découvert finance une partie de l’activité. '.repeat(30).trim(),
].join('\n')

test('nothing is lost and the order is kept', () => {
  assert.equal(words(speechParts(ANSWER).join('\n')), words(ANSWER))
})

test('the first part is short, the next ones longer, none over the limit of the route', () => {
  const parts = speechParts(ANSWER)
  assert.ok(parts.length > 2)
  assert.ok(parts[0].length <= FIRST_PART_CHARS)
  for (const part of parts) assert.ok(part.length <= PART_CHARS, String(part.length))
  assert.ok(PART_CHARS < MAX_SPEAK_CHARS)
})

test('a sentence is not cut when it fits', () => {
  for (const part of speechParts(ANSWER)) assert.match(part, /[.!?]$|mal$/)
})

test('a number of list, « p. 2 » and « M. Girard » are not ends of sentences', () => {
  const filler = 'Les clients paient de plus en plus tard cette année. '.repeat(4).trim()   // 211 characters
  for (const kept of ['2. Relancer les clients en retard.', 'Selon la page (bilan.pdf, p. 2, ligne 4) la marge baisse.',
    'Selon M. Girard la marge baisse.']) {
    const parts = speechParts(`${filler}\n${kept}`)
    assert.ok(parts.some((part) => part.includes(kept)), kept)
  }
})

test('« ! », « ? » and « … » end a sentence too', () => {
  for (const mark of ['!', '?', '…']) {
    const sentence = `Les clients paient de plus en plus tard cette année${mark}`
    for (const part of speechParts(Array(40).fill(sentence).join(' '))) assert.ok(part.endsWith(mark), part.slice(-20))
  }
})

test('titles, lists and tables stay at the start of a line: the server needs it to read them', () => {
  assert.deepEqual(speechParts('## Titre\r\n- Un.\n- Deux.'), ['## Titre\n- Un.\n- Deux.'])
})

test('a very long sentence is cut between two words', () => {
  const text = 'mot '.repeat(600).trim()
  const parts = speechParts(text)
  assert.ok(parts.length > 1)
  for (const part of parts) assert.match(part, /^mot( mot)*$/)
})

test('a table stays in one part, with its headers', () => {
  const table = ['| Poste | N |', '|---|---|', ...Array.from({ length: 40 }, (_, i) => `| Ligne numéro ${i} | ${i} 000 € |`)]
    .join('\n')
  const parts = speechParts(`Voici le détail.\n${table}\nFin.`)
  assert.ok(parts.some((part) => part.includes(table)))
})

test('a text without a space, or a huge table, still respects the limit of the route', () => {
  for (const text of ['a'.repeat(12_000), `| ${'b'.repeat(12_000)} |`]) {
    const parts = speechParts(text)
    assert.ok(parts.every((part) => part.length <= MAX_SPEAK_CHARS))
    assert.equal(parts.join('').length, text.length)
  }
})

test('a part without any word is not sent: the route would refuse it', () => {
  assert.deepEqual(speechParts('---\n***\n🎉\n\n| | |'), [])
  assert.deepEqual(speechParts(''), [])
})

test('each error of the route has a message in the language of the screen', () => {
  assert.equal(speechProblem('not_implemented'), 'notAvailable')
  assert.equal(speechProblem('setup_error'), 'notAvailable')
  assert.equal(speechProblem('rate_limited'), 'rateLimited')
  assert.equal(speechProblem('timeout'), 'timeout')
  assert.equal(speechProblem('api_down'), 'apiDown')
  for (const code of ['provider_error', 'invalid_request', 'constructor']) assert.equal(speechProblem(code), 'failed')
  assert.deepEqual(Object.keys(DICTIONARIES.en.readAloud.problems), Object.keys(DICTIONARIES.fr.readAloud.problems))
})
