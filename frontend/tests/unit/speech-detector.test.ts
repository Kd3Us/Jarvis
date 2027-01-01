// VOI-06: is the user speaking? The detector only gets the loudness of each short piece of sound, so these tests write
// sounds as loudness and time. Written before the implementation (D13).

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { SpeechDetector, TIMES, loudness } from '../../src/voice/speechDetector.ts'
import type { SpeechEvent } from '../../src/voice/speechDetector.ts'

const FRAME = 20
const SILENCE = 0.0005   // -66 dB: a quiet room
const VOICE = 0.1        // -20 dB: somebody at the microphone

// Every event with its time since the beginning, in ms
function listen(detector: SpeechDetector, ...sounds: Array<[level: number, ms: number]>): Array<[SpeechEvent, number]> {
  const events: Array<[SpeechEvent, number]> = []
  let time = 0
  for (const [level, ms] of sounds) {
    for (let done = 0; done < ms; done += FRAME) {
      time += FRAME
      const event = detector.push(level, FRAME)
      if (event) events.push([event, time])
    }
  }
  return events
}

const names = (events: Array<[SpeechEvent, number]>) => events.map(([event]) => event)

// Words and the short holes between them, as in a real sentence
const sentence = (ms: number): Array<[number, number]> =>
  Array.from({ length: Math.round(ms / 400) }, () => [[VOICE, 320], [SILENCE * 4, 80]] as Array<[number, number]>).flat()

describe('a sentence', () => {
  test('it starts, a short silence is a pause, a long one is its end', () => {
    const events = listen(new SpeechDetector(), [SILENCE, 1000], [VOICE, 2000], [SILENCE, 3000])
    assert.deepEqual(names(events), ['start', 'pause', 'end'])
    const [start, pause, end] = events.map(([, time]) => time)
    assert.ok(start > 1000 && start <= 1000 + TIMES.start + FRAME, `start at ${start}`)
    assert.ok(Math.abs(pause - (3000 + TIMES.pause)) <= 80, `pause at ${pause}`)
    assert.ok(Math.abs(end - (3000 + TIMES.end)) <= 80, `end at ${end}`)
  })

  test('the holes between the words are not pauses', () => {
    assert.deepEqual(names(listen(new SpeechDetector(), [SILENCE, 500], ...sentence(6000))), ['start'])
  })

  test('the user goes on after a pause: the same sentence', () => {
    const events = listen(new SpeechDetector(), [SILENCE, 500], [VOICE, 1000], [SILENCE, 900], [VOICE, 1000], [SILENCE, 2000])
    assert.deepEqual(names(events), ['start', 'pause', 'pause', 'end'])
  })

  test('the user speaks as soon as the microphone opens, before a silence was ever heard', () => {
    assert.deepEqual(names(listen(new SpeechDetector(), ...sentence(4000), [SILENCE, 2000])), ['start', 'pause', 'end'])
  })

  test('a new sentence starts after the end of the previous one', () => {
    const events = listen(new SpeechDetector(), [SILENCE, 500], [VOICE, 800], [SILENCE, 2000], [VOICE, 800], [SILENCE, 2000])
    assert.deepEqual(names(events), ['start', 'pause', 'end', 'start', 'pause', 'end'])
  })

  test('the time of the voice is known, without the silence', () => {
    const detector = new SpeechDetector()
    let voiced = 0
    for (const [level, ms] of [[SILENCE, 400], [VOICE, 1000], [SILENCE, 1000]] as Array<[number, number]>) {
      for (let done = 0; done < ms; done += FRAME) {
        detector.push(level, FRAME)
        if (detector.voice) voiced += FRAME
      }
    }
    assert.ok(Math.abs(voiced - 1000) <= 100, `${voiced} ms`)
  })
})

describe('what is not a voice', () => {
  test('a click, a key of the keyboard, a cough far away', () => {
    const clicks = Array.from({ length: 10 }, () => [[0.5, 60], [SILENCE, 340]] as Array<[number, number]>).flat()
    assert.deepEqual(listen(new SpeechDetector(), [SILENCE, 500], ...clicks), [])
    assert.deepEqual(listen(new SpeechDetector(), [SILENCE, 500], [0.002, 3000]), [])   // -54 dB
  })

  test('the last word is weaker than the first one: still the same sentence', () => {
    const noise = 0.005   // -46 dB
    const weak = 0.016    // -36 dB: too weak to start a sentence here
    assert.deepEqual(listen(new SpeechDetector(), [noise, 1000], [weak, 1000]), [])
    const events = listen(new SpeechDetector(), [noise, 1000], [VOICE, 500], [weak, 1000], [noise, 1000])
    assert.deepEqual(names(events), ['start', 'pause'])
    assert.ok(events[1][1] >= 2500 + TIMES.pause, `pause at ${events[1][1]}`)
  })

  test('a click after the last word does not hold the sentence back', () => {
    const events = listen(new SpeechDetector(), [SILENCE, 500], [VOICE, 1000], [SILENCE, 1000], [0.5, 40], [SILENCE, 1000])
    assert.deepEqual(names(events), ['start', 'pause', 'end'])
    assert.ok(events[2][1] <= 1500 + TIMES.end + 80, `end at ${events[2][1]}`)
  })

  test('a room with a steady noise: only what is above it counts', () => {
    const noise = 0.01   // -40 dB
    assert.deepEqual(listen(new SpeechDetector(), [noise, 8000]), [])
    assert.deepEqual(names(listen(new SpeechDetector(), [noise, 1000], [VOICE, 1000], [noise, 2000])), ['start', 'pause', 'end'])
  })

  test('a fan that starts in the middle is noise after a few seconds', () => {
    const events = listen(new SpeechDetector(), [SILENCE, 1000], [0.02, 9000])
    assert.deepEqual(names(events), ['start', 'pause', 'end'])
    assert.ok(events[2][1] < 1000 + 6000, `over at ${events[2][1]}`)
  })

  test('the silence of a microphone that wakes up (zeros) does not make the noise of the room a voice', () => {
    assert.deepEqual(listen(new SpeechDetector(), [0, 300], [0.01, 5000]), [])
  })
})

describe('while Echo speaks', () => {
  const overEcho = () => {
    const detector = new SpeechDetector()
    detector.echoing = true
    return detector
  }

  test('what is left of its voice in the microphone does not interrupt it', () => {
    const left: Array<[number, number]> = Array.from({ length: 12 }, () =>
      [[0.005, 250], [0.001, 150]] as Array<[number, number]>).flat()   // -46 dB, after the echo cancellation
    assert.deepEqual(listen(overEcho(), [SILENCE, 500], ...left), [])
  })

  test('the voice of the user does, as soon as in a silence', () => {
    const events = listen(overEcho(), [SILENCE, 500], [VOICE, 1000], [SILENCE, 2000])
    assert.deepEqual(names(events), ['start', 'pause', 'end'])
    assert.ok(events[0][1] <= 500 + TIMES.start + FRAME, `${events[0][1]}`)
  })

  test('a first word cut in two is heard before the second one', () => {
    const events = listen(overEcho(), [SILENCE, 500], [VOICE, 100], [SILENCE, 40], [VOICE, 180], [SILENCE, 320], [VOICE, 600])
    assert.equal(events[0][0], 'start')
    assert.ok(events[0][1] <= 800, `heard at ${events[0][1]}`)
  })

  // Measured on a synthetic voice: « stop » holds 180 ms above -40 dB, and a laptop microphone weakens it
  test('« stop » is enough, even said away from the microphone; a knock on the table is not', () => {
    for (const level of [VOICE, 0.01]) {
      assert.deepEqual(names(listen(overEcho(), [SILENCE, 500], [level, 180], [SILENCE, 2000])), ['start', 'pause', 'end'])
    }
    assert.deepEqual(listen(overEcho(), [SILENCE, 500], [VOICE, 120], [SILENCE, 1000]), [])
  })
})

test('reset: nothing is left of the sentence in progress', () => {
  const detector = new SpeechDetector()
  listen(detector, [SILENCE, 500], [VOICE, 1000])
  detector.reset()
  assert.deepEqual(listen(detector, [VOICE, 60], [SILENCE, 3000]), [])
})

test('the loudness of a piece of sound', () => {
  assert.equal(loudness(new Float32Array(100)), 0)
  assert.equal(loudness(Float32Array.from([0.5, -0.5, 0.5, -0.5])), 0.5)
  assert.equal(loudness(new Float32Array(0)), 0)
})
