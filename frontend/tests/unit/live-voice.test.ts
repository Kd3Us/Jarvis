// VOI-06, pure parts of the live conversation: the recording given to the API, the sentences of an answer that is still
// being written, and what is heard without being a question (Echo itself, words that nobody said).
// Written before the implementation (D13).

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { completeSentences } from '../../src/voice/speechParts.ts'
import { isInvented, isOwnVoice, isStop } from '../../src/voice/heard.ts'
import { SPEECH_RATE, toSpeechRate, wavOf } from '../../src/voice/wav.ts'

const tone = (frequency: number, rate: number, seconds = 0.1) =>
  Float32Array.from({ length: Math.round(rate * seconds) }, (_, i) => Math.sin((2 * Math.PI * frequency * i) / rate))
const strength = (samples: Float32Array) => Math.sqrt(samples.reduce((sum, s) => sum + s * s, 0) / samples.length)

describe('the recording', () => {
  test('a WAV of 16 kHz, one channel, 16 bits, whose header tells the truth', async () => {
    const samples = Float32Array.from([0, 0.5, -0.5, 1, -1, 2, -2])
    const wav = wavOf([samples.slice(0, 3), samples.slice(3)], SPEECH_RATE)
    assert.equal(wav.type, 'audio/wav')
    const view = new DataView(await wav.arrayBuffer())
    const text = (at: number) => String.fromCharCode(...[0, 1, 2, 3].map((i) => view.getUint8(at + i)))
    assert.deepEqual([text(0), text(8), text(12), text(36)], ['RIFF', 'WAVE', 'fmt ', 'data'])
    assert.equal(view.getUint32(4, true), wav.size - 8)
    assert.deepEqual([view.getUint32(16, true), view.getUint16(20, true), view.getUint16(22, true)], [16, 1, 1])
    assert.deepEqual([view.getUint32(24, true), view.getUint32(28, true)], [16_000, 32_000])
    assert.deepEqual([view.getUint16(32, true), view.getUint16(34, true)], [2, 16])
    assert.equal(view.getUint32(40, true), samples.length * 2)
    // Louder than possible: cut, never folded back to the other side
    assert.deepEqual(samples.length, (wav.size - 44) / 2)
    assert.deepEqual([...samples.keys()].map((i) => view.getInt16(44 + i * 2, true)),
      [0, 16383, -16383, 32767, -32767, 32767, -32767])
  })

  test('the sound of a card at 48 or 44.1 kHz keeps its length and its pitch', () => {
    for (const rate of [48_000, 44_100]) {
      const heard = toSpeechRate(tone(440, rate), rate)
      assert.equal(heard.length, SPEECH_RATE / 10)
      const expected = tone(440, SPEECH_RATE)
      const error = strength(heard.map((s, i) => s - expected[i]))
      assert.ok(error < 0.12, `${rate}: ${error}`)
    }
  })

  test('at the right rate, nothing changes; a piece without sound neither', () => {
    const samples = tone(440, SPEECH_RATE)
    assert.equal(toSpeechRate(samples, SPEECH_RATE), samples)
    assert.equal(toSpeechRate(new Float32Array(0), 48_000).length, 0)
  })
})

describe('the sentences of an answer that is being written', () => {
  const ANSWER = 'Votre marge est de 20 %, d’après la page 2 du bilan. Elle baisse. Le détail est dans le compte rendu.'

  test('a sentence is given when the next one begins, and never changes afterwards', () => {
    let before: string[] = []
    for (let end = 1; end <= ANSWER.length; end += 1) {
      const now = completeSentences(ANSWER.slice(0, end), false)
      assert.deepEqual(now.slice(0, before.length), before)
      before = now
    }
    assert.deepEqual(before, ['Votre marge est de 20 %, d’après la page 2 du bilan.', 'Elle baisse.'])
    assert.deepEqual(completeSentences(ANSWER, true), [...before, 'Le détail est dans le compte rendu.'])
  })

  test('« p. » and « M. » wait for what follows them', () => {
    for (const text of ['Voir p.', 'Voir p. ', 'D’après M. ', 'Le total est de 7 200. ', '2. ']) {
      assert.deepEqual(completeSentences(text, false), [], text)
    }
    assert.deepEqual(completeSentences('Voir p. 2 du bilan. Le', false), ['Voir p. 2 du bilan.'])
  })

  test('a line is a sentence, and a line without words is not', () => {
    assert.deepEqual(completeSentences('## Ce qui va mal\n\n- La marge\n---\nFin', true), ['## Ce qui va mal', '- La marge', 'Fin'])
    assert.deepEqual(completeSentences('', true), [])
  })
})

describe('Echo hears itself', () => {
  const SAID = 'Votre marge brute est de vingt pour cent, contre vingt-cinq l’an dernier. Vos clients paient en 80,54 jours.'

  test('its own words, even with a mistake or without the beginning', () => {
    for (const heard of ['contre vingt-cinq l’an dernier', 'marge brute est de vingt pour cent contre 25 l’an dernier',
      'Vos clients paient en 80,54 jours.', 'pour cent']) assert.ok(isOwnVoice(heard, SAID), heard)
  })

  test('a question about what it says is a question', () => {
    for (const heard of ['Et la marge nette ?', 'Pourquoi ma marge brute baisse ?', 'Stop', 'Attends, reviens à la marge brute',
      'Mes clients paient en combien de jours en moyenne ?', 'Est-ce que la marge brute est bonne pour mon secteur ?',
      // Made of its words
      'Et l’an dernier', 'Et la marge brute', '80,54 jours ?', 'Pourquoi vos clients paient en 80,54 jours']) {
      assert.ok(!isOwnVoice(heard, SAID), heard)
    }
    assert.ok(!isOwnVoice('', SAID) && !isOwnVoice('Bonjour', ''))
  })

  test('figures and units are written in several ways: « 20 % », « 20 pour cent »', () => {
    assert.ok(isOwnVoice('il reste 1 588 800 euros, soit 20 %', 'Il reste 1 588 800 €, soit 20 pour cent des ventes.'))
  })

  test('an amount alone: the dictation writes the figures, the voice says « euros »', () => {
    for (const heard of ['635 900 euros', '0,44 pour cent']) {
      assert.ok(isOwnVoice(heard, 'Votre découvert est de 635 900 €, votre marge nette de 0,44 %.'), heard)
    }
  })

  test('when it asks a question itself, a question can be its own voice', () => {
    assert.ok(isOwnVoice('Voulez-vous le détail ?', 'Votre marge baisse. Voulez-vous le détail ?'))
  })

  test('« stop » asks for silence, also after a few of its words; a question that begins with it does not', () => {
    for (const heard of ['Stop.', 'Stop, stop !', 'Attends', 'Arrête de parler.', 'Une seconde…', 'marge brute est de vingt. Attendez !',
      'Ok, stop.', 'Non, attends.', 'Stop, merci.', 'Stop, Echo !', 'Attendez, s’il vous plaît.']) {
      assert.ok(isStop(heard, SAID), heard)
    }
    for (const heard of ['Attends, et la marge nette ?', 'Quelle est ma marge ?', 'Qu’est-ce qui peut arrêter la baisse, un prêt ? Stop', '', 'Oui', 'Merci, Echo.']) {
      assert.ok(!isStop(heard, SAID), heard)
    }
  })
})

test('a word of its answer is not the user who asks it to stop', () => {
  assert.ok(!isStop('attend', 'Votre banque attend un remboursement.'))
  assert.ok(!isStop('un instant', 'Je relis le bilan, un instant.') && isStop('un instant', 'Votre marge baisse.'))
})

test('the words that the dictation is known to write on a silence are not a question', () => {
  for (const heard of ['Sous-titres réalisés para la communauté d’Amara.org', 'Sous-titrage ST\' 501', 'Merci d\'avoir regardé cette vidéo !',
    '...', '♪', '']) assert.ok(isInvented(heard), heard)
  for (const heard of ['Merci.', 'Oui.', 'Quelle est ma marge ?', '20 %', 'Merci d’avoir regardé mon bilan, et la marge ?']) {
    assert.ok(!isInvented(heard), heard)
  }
})
