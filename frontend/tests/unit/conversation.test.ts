// VOI-06: a live conversation, without React nor browser. The microphone gives written sounds, the dictation, the chat and
// the voice are replaced. What matters: a sentence leaves alone, once and whole; the user is always the one who is listened
// to; Echo never answers itself. Written before the implementation (D13).

import assert from 'node:assert/strict'
import { beforeEach, describe, test } from 'node:test'
import { Conversation, IDLE_MS, LONGEST_MS } from '../../src/voice/conversation.ts'
import type { ConversationView, VoiceEvents } from '../../src/voice/conversation.ts'

const RATE = 16_000
const FRAME = 20
const ANSWER = 'Votre marge brute est de 20 %. Elle baisse de cinq points. Le détail est dans le compte rendu.'

type Listener = { onText: (piece: string) => void; onRestart: (tools: string[]) => void }

class Voice {
  said = ''
  speaking = false
  log: string[] = []
  events: VoiceEvents
  constructor(events: VoiceEvents) {
    this.events = events
  }
  add(sentence: string) { this.log.push(sentence) }
  close() { this.log.push('fin') }
  pause() { this.speaking = false; this.log.push('pause') }
  resume() { this.speaking = true; this.log.push('reprise') }
  stop() { this.speaking = false; this.log.push('stop') }
  // The loudspeakers: the first sound of what was given so far, then its end
  sound() {
    this.said = this.log.filter((entry) => !['fin', 'pause', 'reprise', 'stop'].includes(entry)).join(' ')
    this.speaking = true
    this.events.onSound(false)
  }
  end() {
    this.speaking = false
    this.events.onEnd()
  }
}

let time: number
let view: ConversationView
let views: ConversationView[]
let microphone: { give: (samples: Float32Array) => void; lose: () => void; closed: number; open: () => Promise<void> }
let written: Array<{ ms: number; answer: (text: string) => Promise<void>; fail: (code: string) => Promise<void> }>
let asked: Array<{ question: string; at: number; hear: Listener; answer: (whole: string | null) => Promise<void> }>
let voices: Voice[]
let givenBack: string[]
let conversation: Conversation

const settle = () => new Promise((done) => setImmediate(done))

beforeEach(async () => {
  time = 0
  views = []
  written = []
  asked = []
  voices = []
  givenBack = []
  let opened: (rate: { rate: number; close: () => void }) => void = () => {}
  microphone = { give: () => {}, lose: () => {}, closed: 0, open: async () => {} }
  conversation = new Conversation({
    openMicrophone: (onSound, onLost) => {
      Object.assign(microphone, { give: onSound, lose: onLost })
      return new Promise((resolve) => {
        opened = resolve
      })
    },
    transcribe: (recording) => new Promise((resolve, reject) => {
      written.push({
        ms: ((recording.size - 44) / 2 / RATE) * 1000,
        answer: async (text) => {
          resolve({ text, stub: false })
          await settle()
        },
        fail: async (code) => {
          reject(Object.assign(new Error('x'), { code }))
          await settle()
        },
      })
    }),
    ask: (question, hear) => new Promise((resolve) => {
      asked.push({ question, at: time, hear, answer: async (whole) => {
        resolve(whole)
        await settle()
      } })
    }),
    voice: (events) => {
      voices.push(new Voice(events))
      return voices[voices.length - 1]
    },
    giveBack: (text) => givenBack.push(text),
    now: () => time,
    onChange: (next) => {
      view = next
      views.push(next)
    },
  })
  microphone.open = async () => {
    opened({ rate: RATE, close: () => { microphone.closed += 1 } })
    await settle()
  }
  conversation.start()
})

function hear(level: number, ms: number) {
  for (let done = 0; done < ms; done += FRAME) {
    time += FRAME
    microphone.give(new Float32Array((RATE * FRAME) / 1000).fill(level))
  }
}
// Words, and the short holes between them
function speak(ms = 1000) {
  for (let done = 0; done < ms; done += 400) {
    hear(0.1, Math.min(320, ms - done))
    if (ms - done > 320) hear(0.001, 80)
  }
}
const quiet = (ms: number) => hear(0.0005, ms)

// A question from the first word to the first sentence of its answer, spoken
async function exchange(question = 'Quelle est ma marge ?', answer = ANSWER) {
  speak()
  quiet(600)
  await written.at(-1)!.answer(question)
  quiet(1200)
  const last = asked.at(-1)!
  last.hear.onText(answer)
  voices.at(-1)!.sound()
  return last
}

describe('a question', () => {
  test('nothing is listened to before the microphone is open', async () => {
    assert.equal(view.phase, 'asking')
    await microphone.open()
    assert.equal(view.phase, 'listening')
    quiet(3000)
    assert.deepEqual([written.length, asked.length, view.phase], [0, 0, 'listening'])
  })

  test('the text is shown at the first silence, and leaves alone at the end of it', async () => {
    await microphone.open()
    quiet(500)
    speak(1000)
    assert.equal(view.phase, 'hearing')
    quiet(600)
    assert.equal(written.length, 1)
    // The 500 ms of silence before the first word, the sentence, and the silence that made it a pause
    assert.ok(Math.abs(written[0].ms - 2040) <= 100, `${written[0].ms} ms`)
    await written[0].answer(' Quelle est ma marge ? ')
    assert.deepEqual([view.heard, asked.length], ['Quelle est ma marge ?', 0])
    quiet(500)
    assert.equal(asked.length, 0)
    quiet(600)
    assert.deepEqual(asked.map((one) => one.question), ['Quelle est ma marge ?'])
    assert.equal(written.length, 1, 'the same sound is not written twice')
    assert.equal(view.phase, 'thinking')
  })

  test('a dictation slower than the silence: the question leaves when its text comes', async () => {
    await microphone.open()
    speak()
    quiet(2000)
    assert.deepEqual([view.phase, asked.length], ['writing', 0])
    await written[0].answer('Et la marge nette ?')
    assert.deepEqual(asked.map((one) => one.question), ['Et la marge nette ?'])
  })

  test('the user goes on after a pause: one question, with all the words', async () => {
    await microphone.open()
    speak()
    quiet(700)
    await written[0].answer('Quelle est ma marge')
    speak()
    quiet(700)
    assert.equal(written.length, 2)
    assert.ok(written[1].ms > written[0].ms + 1000)
    await written[1].answer('Quelle est ma marge, et celle de mon secteur ?')
    quiet(1000)
    assert.deepEqual(asked.map((one) => one.question), ['Quelle est ma marge, et celle de mon secteur ?'])
  })

  test('the user goes on when the question was about to leave: still one question', async () => {
    await microphone.open()
    speak()
    quiet(1700)
    assert.equal(view.phase, 'writing')
    speak()
    await written[0].answer('Quelle est ma marge')
    assert.equal(asked.length, 0)
    quiet(1700)
    await written.at(-1)!.answer('Quelle est ma marge brute ?')
    assert.deepEqual(asked.map((one) => one.question), ['Quelle est ma marge brute ?'])
  })

  test('a long sentence is shown while it is said, one request at a time', async () => {
    await microphone.open()
    speak(6000)
    assert.equal(written.length, 1)
    await written[0].answer('Je voudrais savoir')
    assert.equal(view.heard, 'Je voudrais savoir')
    speak(3000)
    assert.equal(written.length, 2)
    assert.equal(asked.length, 0)
    await written[1].answer('Je voudrais savoir pourquoi mes clients')
    quiet(1700)
    while (asked.length === 0 && written.length < 5) await written.at(-1)!.answer('Je voudrais savoir pourquoi mes clients paient tard.')
    assert.deepEqual(asked.map((one) => one.question), ['Je voudrais savoir pourquoi mes clients paient tard.'])
  })

  test('a sentence that never ends leaves after 30 seconds, and says so', async () => {
    await microphone.open()
    speak(LONGEST_MS + 200)
    while (asked.length === 0 && written.length < 40) await written.at(-1)!.answer('Une très longue question')
    assert.equal(asked.length, 1)
    assert.equal(view.note, 'tooLong')
    assert.ok(Math.max(...written.map((one) => one.ms)) <= LONGEST_MS + 1000)
    // What is still being said is neither another question nor an interruption: Echo answers what it has heard
    asked[0].hear.onText(ANSWER)
    voices[0].sound()
    assert.ok(view.note === null && view.durations, 'the durations take the place of the note')
    const requests = written.length
    speak(3000)
    assert.deepEqual([written.length, voices[0].speaking, view.phase], [requests, true, 'speaking'])
    quiet(700)
    speak(600)
    assert.deepEqual([voices[0].speaking, view.phase], [false, 'hearing'], 'after a silence, it listens again')
  })

  test('a question that lasts just under 30 seconds: nothing is lost, nor what is said after it', async () => {
    for (const silence of [1000, 1700]) {   // the limit comes in the middle of the silence
      await microphone.open()
      speak(29_200)
      quiet(silence)
      const before = asked.length
      while (asked.length === before && written.length < 80) await written.at(-1)!.answer('Une longue question')
      assert.equal(view.note, null)
      speak()
      assert.equal(view.phase, 'hearing', `${silence} ms`)
      conversation.hush()
      quiet(1700)
      await written.at(-1)!.answer('')
      await asked.at(-1)!.answer('Oui.')
    }
  })

  test('a dictation as long as a question: the next one is heard', async () => {
    await microphone.open()
    speak()
    quiet(LONGEST_MS)
    await written[0].answer('Quelle est ma marge ?')
    assert.deepEqual([asked.length, view.note], [1, null])
    speak()
    assert.equal(view.phase, 'hearing')
  })

  test('a rhythm of short words does not ask for the text at each hole', async () => {
    await microphone.open()
    for (let said = 0; said < 10; said += 1) {
      speak(1000)
      if (said > 2) await written.at(-1)!.answer('Je voudrais')   // comes in the middle of a word or of a hole
    }
    assert.ok(written.length <= 4, `${written.length} requests for 10 s`)
  })

  test('a noise, or words that nobody said, is not a question', async () => {
    await microphone.open()
    for (const text of ['', 'Sous-titres réalisés para la communauté d’Amara.org']) {
      speak(800)
      quiet(600)
      await written.at(-1)!.answer(text)
      assert.deepEqual([view.phase, view.heard], ['hearing', ''])
      quiet(1100)
      assert.deepEqual([asked.length, view.phase, view.note], [0, 'listening', 'notUnderstood'])
    }
    speak(240)
    assert.equal(view.note, null, 'the note leaves with the next sentence')
    quiet(1700)
    await written.at(-1)!.answer('')
    assert.deepEqual([view.phase, view.note], ['listening', null], 'a door is not worth a message')
  })

  test('the sound of a sentence begins just before it, not in the one before', async () => {
    await microphone.open()
    quiet(2000)
    speak(720)
    quiet(1700)
    await written[0].answer('Quelle est ma marge ?')
    quiet(200)
    speak(720)
    quiet(600)
    assert.ok(written[1].ms <= 1700 - 1500 + 200 + 720 + 600, `${written[1].ms} ms`)
  })
})

describe('the answer', () => {
  test('its first sentence is spoken before the answer is complete, then the others in order', async () => {
    await microphone.open()
    speak()
    quiet(600)
    await written[0].answer('Quelle est ma marge ?')
    quiet(1200)
    const { hear: listener, answer } = asked[0]
    listener.onText('Votre marge brute est de 20')
    assert.deepEqual(voices[0].log, [])
    listener.onText(' %. Elle')
    assert.deepEqual(voices[0].log, ['Votre marge brute est de 20 %.'])
    voices[0].sound()
    assert.equal(view.phase, 'speaking')
    await answer(ANSWER)
    assert.deepEqual(voices[0].log, ['Votre marge brute est de 20 %.', 'Elle baisse de cinq points.',
      'Le détail est dans le compte rendu.', 'fin'])
    voices[0].end()
    assert.equal(view.phase, 'listening')
  })

  test('a text taken back is not spoken: the voice starts again with the new one', async () => {
    await microphone.open()
    const last = await exchange('Mes remises ?', 'Je vais relire le bilan. Un')
    last.hear.onRestart(['lire_document'])
    assert.equal(voices[0].log.at(-1), 'stop')
    last.hear.onText('Vos remises pèsent. Elles')
    assert.deepEqual(voices[1].log, ['Vos remises pèsent.'])
    await last.answer('Une autre réponse, écrite par le code.')   // the stored answer is the one that counts
    assert.equal(voices[1].log.at(-1), 'stop')
    assert.deepEqual(voices[2].log, ['Une autre réponse, écrite par le code.', 'fin'])
  })

  test('a sentence that only announces a tool is not the answer: Echo thinks again, and the wait is the one of the answer', async () => {
    await microphone.open()
    const last = await exchange('Mes remises ?', 'Je vais relire le bilan. Un')
    const announced = view.durations!.total
    last.hear.onRestart(['lire_document'])
    assert.equal(view.phase, 'thinking')
    time += 9000
    last.hear.onText('Vos remises pèsent. Elles')
    voices[1].sound()
    assert.equal(view.phase, 'speaking')
    assert.ok(view.durations!.total >= announced + 9000, `${view.durations!.total}`)
  })

  test('the durations of each step, and of what the user has waited for', async () => {
    await microphone.open()
    speak(1000)
    quiet(600)
    time += 300                                // the dictation answers
    await written[0].answer('Quelle est ma marge ?')
    quiet(1000)
    assert.equal(asked.length, 1)
    time = asked[0].at + 900
    asked[0].hear.onText(ANSWER)
    time += 460
    voices[0].sound()
    const { text, wait, answer, voice, total } = view.durations!
    assert.ok(Math.abs(answer - 900) <= 50 && Math.abs(voice - 460) <= 150, `${answer} ${voice}`)
    assert.ok(text! >= 300 && text! <= 400, `${text}`)
    assert.ok(Math.abs(wait - (asked[0].at - 1000)) <= 150, `${wait}`)   // the silence, and the dictation during it
    // Written with one decimal on the screen, where the parts must make the whole
    assert.deepEqual([text, wait, answer, voice, total].map((ms) => ms! % 100), [0, 0, 0, 0, 0])
    assert.equal(total, wait + answer + voice)
    time += 3000
    voices[0].sound()                          // its second sentence
    voices[0].end()
    assert.deepEqual(view.durations, { text, wait, answer, voice, total }, 'still there while the user thinks')
    conversation.say('Et la marge nette ?')
    assert.equal(view.durations, null, 'the next answer has its own')
  })

  test('a question typed during the conversation is answered aloud too, and there is no dictation to measure', async () => {
    await microphone.open()
    conversation.say('Et la marge nette ?')
    asked[0].hear.onText(ANSWER)
    time += 200
    voices[0].sound()
    assert.deepEqual([view.durations?.text, view.durations?.wait, view.durations?.total], [null, 0, 200])
  })

  test('a typed question replaces the sentence in progress, and the next one is heard', async () => {
    await microphone.open()
    speak()
    quiet(600)
    speak(400)
    conversation.say('Et mes ventes ?')
    await written[0].answer('Quelle est ma marge')
    assert.deepEqual([asked.map((one) => one.question), view.heard, view.phase], [['Et mes ventes ?'], '', 'thinking'])
    speak()
    quiet(1700)
    await written.at(-1)!.answer('Et ma trésorerie ?')
    await asked[0].answer(ANSWER)
    assert.deepEqual(asked.map((one) => one.question), ['Et mes ventes ?', 'Et ma trésorerie ?'])
  })

  test('no voice: the reason is shown, and the conversation goes on', async () => {
    await microphone.open()
    speak()
    quiet(600)
    await written[0].answer('Quelle est ma marge ?')
    quiet(1200)
    asked[0].hear.onText(ANSWER)
    voices[0].events.onProblem('timeout')
    assert.deepEqual([view.problem, view.phase, view.durations], [{ from: 'voice', problem: 'timeout' }, 'listening', null])
  })

  test('no answer: the chat says why, the microphone is closed', async () => {
    await microphone.open()
    speak()
    quiet(600)
    await written[0].answer('Quelle est ma marge ?')
    quiet(1200)
    await asked[0].answer(null)
    assert.deepEqual([view.phase, microphone.closed, givenBack], ['off', 1, ['Quelle est ma marge ?']])
  })
})

describe('the user speaks over Echo', () => {
  test('Echo is silent at once, listens, and answers the new question only', async () => {
    await microphone.open()
    const first = await exchange()
    speak(400)
    assert.deepEqual([voices[0].log.at(-1), view.phase], ['pause', 'hearing'])
    speak(600)
    quiet(1700)
    await written.at(-1)!.answer('Et la marge nette ?')
    assert.equal(voices[0].log.at(-1), 'stop')
    assert.equal(asked.length, 1, 'one question at a time: the first one is still being answered')
    first.hear.onText(' Encore une phrase. Et une autre.')
    await first.answer(`${ANSWER} Encore une phrase.`)
    assert.equal(voices[0].log.at(-1), 'stop', 'nothing more of the first answer is spoken')
    assert.deepEqual(asked.map((one) => one.question), ['Quelle est ma marge ?', 'Et la marge nette ?'])
    asked[1].hear.onText('Elle est de 0,44 %. Elle')
    assert.deepEqual(voices[1].log, ['Elle est de 0,44 %.'])
  })

  test('before the first word of the answer too', async () => {
    await microphone.open()
    speak()
    quiet(600)
    await written[0].answer('Quelle est ma marge ?')
    quiet(1200)
    speak()
    asked[0].hear.onText(ANSWER)
    quiet(1700)
    await written.at(-1)!.answer('Non, mes ventes.')
    await asked[0].answer(ANSWER)
    assert.equal(asked[1].question, 'Non, mes ventes.')
    assert.ok(!voices[0].speaking && voices[0].log.at(-1) === 'stop')
  })

  test('a sentence cut by a long silence: its pieces are one question', async () => {
    await microphone.open()
    for (const words of ['Je voudrais savoir', 'pourquoi ma marge a baissé', 'par rapport à l’année dernière.']) {
      speak()
      quiet(600)
      await written.at(-1)!.answer(words)
      quiet(1200)
    }
    assert.equal(view.heard, 'pourquoi ma marge a baissé par rapport à l’année dernière.')
    await asked[0].answer('Je vous écoute.')
    assert.deepEqual(asked.map((one) => one.question),
      ['Je voudrais savoir', 'pourquoi ma marge a baissé par rapport à l’année dernière.'])
  })

  test('the user speaks when a waiting question is answered: Echo waits for the end of the sentence', async () => {
    await microphone.open()
    speak()
    quiet(600)
    await written[0].answer('Quelle est ma marge ?')
    quiet(1200)
    speak()
    quiet(600)
    await written[1].answer('Non, mes ventes.')
    quiet(1200)                                   // waits for the end of the first answer
    speak(800)
    await asked[0].answer(ANSWER)
    asked[1].hear.onText('Elles montent. Elles')
    assert.deepEqual([asked[1].question, voices[1].log[0], view.phase], ['Non, mes ventes.', 'pause', 'hearing'])
    quiet(1700)
    await written.at(-1)!.answer('')
    assert.deepEqual([voices[1].log.at(-1), view.interruptible], ['reprise', true])
  })

  test('the abandoned question fails: the next one is asked, and nothing comes back', async () => {
    await microphone.open()
    const first = await exchange()
    speak()
    quiet(1700)
    await written.at(-1)!.answer('Parle-moi plutôt de mes ventes.')
    await first.answer(null)
    assert.deepEqual([asked[1].question, view.phase, givenBack], ['Parle-moi plutôt de mes ventes.', 'thinking', []])
  })

  test('« stop », « attends »: silence, and no question', async () => {
    await microphone.open()
    for (const words of ['Stop.', 'Attends, attends !', 'marge brute est de 20 %. Stop !']) {
      const { answer } = await exchange()
      const questions = asked.length
      speak(500)
      quiet(1700)
      await written.at(-1)!.answer(words)
      assert.deepEqual([voices.at(-1)!.log.at(-1), view.phase, asked.length], ['stop', 'listening', questions], words)
      await answer(ANSWER)
    }
    assert.equal(view.interruptible, true)
  })

  test('a noise that would be a voice in a silent room is not one while Echo speaks', async () => {
    await microphone.open()
    await exchange()
    hear(0.004, 400)
    assert.deepEqual([voices[0].speaking, view.phase], [true, 'speaking'])
    voices[0].end()
    quiet(1000)
    hear(0.004, 800)
    assert.equal(view.phase, 'hearing')
    quiet(1700)
    await written.at(-1)!.answer('')
    assert.deepEqual([view.phase, view.note], ['listening', 'notUnderstood'], 'no answer to go on with')
  })

  test('« stop » when another question waits: it is not answered, and comes back', async () => {
    await microphone.open()
    const { answer } = await exchange()
    for (const words of ['Et la marge nette ?', 'Non, stop.']) {
      speak(500)
      quiet(1700)
      await written.at(-1)!.answer(words)
    }
    assert.deepEqual([givenBack, view.phase], [['Et la marge nette ?'], 'listening'])
    speak(500)
    quiet(1700)
    await written.at(-1)!.answer('Et mes ventes ?')
    assert.equal(view.heard, 'Et mes ventes ?')
    conversation.hush()                          // « Nouvelle conversation » does the same
    assert.deepEqual([givenBack.at(-1), view.heard, view.phase], ['Et mes ventes ?', '', 'listening'])
    await answer(ANSWER)
    assert.equal(asked.length, 1)
  })

  test('the answer fails while the user speaks: its question comes back, and the user is listened to', async () => {
    await microphone.open()
    const { answer } = await exchange()
    speak()
    await answer(null)
    assert.deepEqual([view.phase, givenBack], ['hearing', ['Quelle est ma marge ?']])
    quiet(1700)
    await written.at(-1)!.answer('')
    assert.equal(view.phase, 'listening')
    speak()
    quiet(1700)
    await written.at(-1)!.answer('Et mes ventes ?')
    assert.equal(asked[1].question, 'Et mes ventes ?')
  })

  test('a cough: the voice goes on where it was', async () => {
    await microphone.open()
    await exchange()
    speak(500)
    quiet(1700)
    await written.at(-1)!.answer('')
    assert.deepEqual([voices[0].log.at(-1), view.phase, asked.length], ['reprise', 'speaking', 1])
    assert.equal(view.note, null)
  })

  test('Echo never answers itself: its own words are dropped and the voice goes on', async () => {
    await microphone.open()
    await exchange()
    speak(720)
    quiet(1700)
    await written.at(-1)!.answer('Votre marge brute est de 20 %')
    assert.deepEqual([voices[0].log.at(-1), asked.length, view.heard], ['reprise', 1, ''])
  })

  test('nor the words that announced a tool, nor those of the answer before', async () => {
    await microphone.open()
    const first = await exchange('Mes remises ?', 'Je vais relire le bilan de votre entreprise. Un')
    speak(720)
    first.hear.onRestart(['lire_document'])
    quiet(1700)
    await written.at(-1)!.answer('relire le bilan de votre')
    assert.equal(asked.length, 1)
    await first.answer(ANSWER)
    voices.at(-1)!.sound()
    quiet(200)
    conversation.say('Et la marge nette ?')
    speak(720)                                    // the loudspeakers have just gone silent
    quiet(1700)
    await written.at(-1)!.answer('Votre marge brute est de 20 %.')
    await asked[1].answer(ANSWER)
    assert.deepEqual(asked.map((one) => one.question), ['Mes remises ?', 'Et la marge nette ?'])
  })

  test('once it is silent, its own words can be a question', async () => {
    await microphone.open()
    const first = await exchange()
    await first.answer(ANSWER)
    voices[0].end()
    quiet(1000)
    speak(720)
    quiet(1700)
    await written.at(-1)!.answer('Votre marge brute est de 20 %')
    assert.equal(asked[1]?.question, 'Votre marge brute est de 20 %')
  })

  test('the answer starts again while the user speaks: the new voice waits too', async () => {
    await microphone.open()
    const last = await exchange('Mes remises ?', 'Je vais relire le bilan. Un')
    speak(720)
    last.hear.onRestart(['lire_document'])
    last.hear.onText('Vos remises pèsent. Elles')
    assert.deepEqual(voices[1].log, ['pause', 'Vos remises pèsent.'])
    quiet(1700)
    await written.at(-1)!.answer('')
    assert.equal(voices[1].log.at(-1), 'reprise')
  })

  test('little of what comes before the voice is kept while Echo speaks: it would be its own words', async () => {
    await microphone.open()
    await exchange()
    quiet(2000)
    speak(720)
    quiet(600)
    assert.equal(written.length, 2)
    assert.ok(written[1].ms <= 500 + 720 + 600, `${written[1].ms} ms`)
  })

  test('nor the end of its answer, still in the room', async () => {
    await microphone.open()
    const first = await exchange()
    await first.answer(ANSWER)
    voices[0].sound()   // the last sentence
    quiet(200)
    voices[0].end()
    speak(720)
    quiet(1700)
    await written.at(-1)!.answer('Le détail est dans le compte rendu.')
    assert.deepEqual([asked.length, view.phase], [1, 'listening'])
  })

  test('after two false alarms it no longer listens while it speaks, and says so; the button still stops it', async () => {
    await microphone.open()
    await exchange()
    for (const words of ['Votre marge brute est de 20 %', '']) {
      speak(720)
      quiet(1700)
      await written.at(-1)!.answer(words)
    }
    assert.deepEqual([view.note, view.interruptible], ['deaf', false])
    const requests = written.length
    speak(3000)
    assert.deepEqual([written.length, view.phase, voices[0].speaking], [requests, 'speaking', true])
    conversation.hush()
    assert.deepEqual([voices[0].log.at(-1), view.phase], ['stop', 'listening'])
    speak()
    quiet(600)
    assert.equal(written.length, requests + 1, 'it listens again once it is silent')
  })

  test('the same, with the end of a question that was too long: the next one is heard', async () => {
    await microphone.open()
    const first = await exchange()
    for (const noise of ['', '']) {
      speak(720)
      quiet(1700)
      await written.at(-1)!.answer(noise)
    }
    await first.answer(ANSWER)
    voices[0].end()
    speak(LONGEST_MS + 200)
    while (asked.length === 1 && written.length < 40) await written.at(-1)!.answer('Une très longue question')
    asked[1].hear.onText(ANSWER)
    voices[1].sound()
    speak(1000)
    voices[1].end()
    speak(1000)
    assert.equal(view.phase, 'hearing')
  })
})

test('a question or a « stop » said over Echo shows that the user can be heard: the false alarms before it no longer count', async () => {
  await microphone.open()
  for (const heard of ['Et la marge nette ?', 'Stop.']) {
    const { answer } = await exchange()
    for (const words of ['', heard]) {
      speak(720)
      quiet(1700)
      await written.at(-1)!.answer(words)
    }
    await answer(ANSWER)
    if (asked.length === 2) await asked[1].answer('')
  }
  await exchange()
  speak(720)
  quiet(1700)
  await written.at(-1)!.answer('')
  assert.deepEqual([view.interruptible, view.phase], [true, 'speaking'])
})

test('two noises while Echo thinks are not false alarms: it still listens while it speaks', async () => {
  await microphone.open()
  speak()
  quiet(600)
  await written[0].answer('Quelle est ma marge ?')
  quiet(1200)
  for (const noise of ['', '']) {
    speak(600)
    quiet(1700)
    await written.at(-1)!.answer(noise)
  }
  assert.deepEqual([view.interruptible, view.phase], [true, 'thinking'])
})

describe('the end', () => {
  test('a click closes the microphone and the voice, and nothing leaves afterwards', async () => {
    await microphone.open()
    await exchange()
    speak(1000)
    const request = written.length
    quiet(600)
    conversation.end()
    conversation.end()
    assert.deepEqual([view.phase, microphone.closed, voices[0].log.at(-1)], ['off', 1, 'stop'])
    await written.at(-1)!.answer('Une question')
    quiet(3000)
    speak()
    quiet(3000)
    assert.equal(written.length, request + 1)
    assert.equal(asked.length, 1)
  })

  test('a question that was waiting comes back', async () => {
    await microphone.open()
    await exchange()
    speak()
    quiet(1700)
    await written.at(-1)!.answer('Et la marge nette ?')
    conversation.end()
    assert.deepEqual(givenBack, ['Et la marge nette ?'])
  })

  test('the answer in progress fails after the end: its question comes back', async () => {
    await microphone.open()
    const { answer } = await exchange()
    conversation.end()
    assert.deepEqual(givenBack, [])
    await answer(null)
    assert.deepEqual([givenBack, microphone.closed], [['Quelle est ma marge ?'], 1])
  })

  test('closed while the browser asks for the microphone: it is released as soon as it is given', async () => {
    conversation.end()
    await microphone.open()
    assert.deepEqual([view.phase, microphone.closed], ['off', 1])
  })

  test('two minutes without a word, and the microphone is closed', async () => {
    await microphone.open()
    quiet(IDLE_MS + 100)
    assert.deepEqual([view.phase, view.note, microphone.closed], ['off', 'idle', 1])
  })

  test('the time Echo speaks is not a silence of the user', async () => {
    await microphone.open()
    quiet(IDLE_MS - 1000)
    await exchange()
    quiet(5000)
    assert.equal(view.phase, 'speaking')
    voices[0].end()
    quiet(IDLE_MS - 1000)
    assert.equal(view.phase, 'listening')
  })

  test('the microphone is unplugged', async () => {
    await microphone.open()
    microphone.lose()
    assert.deepEqual([view.phase, view.problem], ['off', { from: 'dictation', problem: 'noMicrophone' }])
  })
})

describe('the dictation fails', () => {
  test('once: the reason is shown, the conversation goes on', async () => {
    await microphone.open()
    speak()
    quiet(600)
    await written[0].fail('timeout')
    assert.equal(view.problem, null, 'the sentence is not over: it is asked again at its end')
    quiet(1200)
    await written[1].fail('timeout')
    assert.deepEqual([view.phase, view.problem], ['listening', { from: 'dictation', problem: 'timeout' }])
    speak()
    quiet(600)
    await written[2].answer('Quelle est ma marge ?')
    quiet(1200)
    assert.deepEqual([asked.length, view.problem], [1, null])
  })

  test('in the middle of a sentence: asked again at the next silence or after more words, not at once', async () => {
    await microphone.open()
    speak(4000)
    assert.equal(written.length, 1)
    await written[0].fail('rate_limited')
    speak(1000)
    assert.equal(written.length, 1)
    speak(2000)
    assert.equal(written.length, 2)
  })

  test('the user went on meanwhile: the whole sentence is asked again', async () => {
    await microphone.open()
    speak()
    quiet(600)
    speak()
    quiet(1700)
    assert.deepEqual([written.length, view.phase], [1, 'writing'])
    await written[0].fail('timeout')
    assert.deepEqual([written.length, view.problem], [2, null])
    await written[1].answer('Quelle est ma marge brute ?')
    assert.equal(asked[0].question, 'Quelle est ma marge brute ?')
  })

  test('over Echo: it goes on where it was', async () => {
    await microphone.open()
    await exchange()
    speak(720)
    quiet(1700)
    await written.at(-1)!.fail('timeout')       // at the first silence
    await written.at(-1)!.fail('timeout')       // at the end
    assert.deepEqual([voices[0].log.at(-1), view.phase, asked.length], ['reprise', 'speaking', 1])
  })

  test('for good (not installed): the microphone is closed', async () => {
    await microphone.open()
    speak()
    quiet(1700)
    await written.at(-1)!.fail('not_implemented')
    assert.deepEqual([view.phase, view.problem, microphone.closed], ['off', { from: 'dictation', problem: 'notAvailable' }, 1])
  })
})

test('while the screen is locked (an approval in progress), a question waits', async () => {
  await microphone.open()
  conversation.lock(true)
  speak()
  quiet(600)
  await written[0].answer('Quelle est ma marge ?')
  quiet(1200)
  assert.deepEqual([asked.length, view.phase], [0, 'thinking'])
  conversation.lock(false)
  assert.equal(asked.length, 1)
})

test('the fixed text or the fixed sound of the development mode is told', async () => {
  await microphone.open()
  await exchange()
  assert.equal(view.stub, false)
  voices[0].events.onSound(true)
  assert.equal(view.stub, true)
})

test('the screen is told only when something changes', async () => {
  await microphone.open()
  const before = views.length
  quiet(10_000)
  speak(2000)
  assert.equal(views.length, before + 1, 'Echo hears the user')
})
