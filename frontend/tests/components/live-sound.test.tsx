// VOI-06: the two ends of the live conversation that touch the browser. The microphone: what is asked of it, and that it is
// always released. The loudspeakers: the sentences in order, held, taken back. Everything of the browser is replaced.

import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { openMicrophone } from '../../src/voice/microphone.ts'
import { SpeechQueue } from '../../src/voice/speechQueue.ts'
import { FRONTEND } from '../paths.ts'

afterEach(() => {
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'mediaDevices')
})

// --- the microphone ----------------------------------------------------------------------------------------------

class Track extends EventTarget {
  stopped = false
  stop() {
    this.stopped = true
  }
}

class FakeContext {
  static made: FakeContext[] = []
  static missing = false       // the file of the sound thread cannot be loaded
  static onlyItsRate = false   // Firefox
  readonly sampleRate: number
  readonly destination = {}
  loaded: string[] = []
  state = 'suspended'
  audioWorklet = {
    addModule: async (url: string) => {
      if (FakeContext.missing) throw new DOMException('', 'AbortError')
      this.loaded.push(url)
    },
  }
  constructor(options: { sampleRate?: number } = {}) {
    this.sampleRate = options.sampleRate ?? 48_000
    FakeContext.made.push(this)
  }
  createMediaStreamSource() {
    if (FakeContext.onlyItsRate && this.sampleRate !== 48_000) throw new DOMException('', 'NotSupportedError')
    return { connect: vi.fn() }
  }
  async resume() {
    this.state = 'running'
  }
  async close() {
    this.state = 'closed'
  }
}

class FakeNode {
  static made: FakeNode[] = []
  readonly port: { onmessage: ((event: { data: Float32Array }) => void) | null } = { onmessage: null }
  connect = vi.fn()
  constructor() {
    FakeNode.made.push(this)
  }
}

describe('the microphone', () => {
  let track: Track
  let getUserMedia: ReturnType<typeof vi.fn>

  beforeEach(() => {
    track = new Track()
    FakeContext.made = []
    FakeContext.missing = false
    FakeContext.onlyItsRate = false
    FakeNode.made = []
    getUserMedia = vi.fn(async () => ({ getTracks: () => [track] }))
    vi.stubGlobal('AudioContext', FakeContext)
    vi.stubGlobal('AudioWorkletNode', FakeNode)
    Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia }, configurable: true })
  })

  test('the browser takes the voice of Echo off it, and gives pieces of sound at 16 kHz', async () => {
    const onSound = vi.fn()
    const microphone = await openMicrophone(onSound, () => {})
    expect(getUserMedia).toHaveBeenCalledWith({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
    expect(microphone.rate).toBe(16_000)
    expect(FakeContext.made[0].loaded).toEqual(['/voice-capture.js'])
    expect(FakeContext.made[0].state).toBe('running')
    const piece = new Float32Array(320)
    FakeNode.made[0].port.onmessage?.({ data: piece })
    expect(onSound).toHaveBeenCalledWith(piece)
    microphone.close()
    expect([track.stopped, FakeContext.made[0].state]).toEqual([true, 'closed'])
  })

  test('Firefox keeps the rate of the sound card', async () => {
    FakeContext.onlyItsRate = true
    const microphone = await openMicrophone(() => {}, () => {})
    expect(microphone.rate).toBe(48_000)
    expect(FakeContext.made.map(({ state }) => state)).toEqual(['closed', 'running'])
  })

  test('unplugged: the page is told', async () => {
    const onLost = vi.fn()
    await openMicrophone(() => {}, onLost)
    track.dispatchEvent(new Event('ended'))
    expect(onLost).toHaveBeenCalledTimes(1)
  })

  test('released when the rest fails', async () => {
    FakeContext.missing = true
    await expect(openMicrophone(() => {}, () => {})).rejects.toThrow('capture')
    expect([track.stopped, FakeContext.made[0].state]).toEqual([true, 'closed'])
  })

  test('a browser without a sound thread, or a page that is not allowed to listen', async () => {
    vi.stubGlobal('AudioWorkletNode', undefined)
    await expect(openMicrophone(() => {}, () => {})).rejects.toMatchObject({ name: 'NoLiveSound' })
    vi.stubGlobal('AudioWorkletNode', FakeNode)
    Object.defineProperty(navigator, 'mediaDevices', { value: undefined, configurable: true })
    await expect(openMicrophone(() => {}, () => {})).rejects.toMatchObject({ name: 'NoLiveSound' })
    expect(getUserMedia).not.toHaveBeenCalled()
  })

  test('the file of the sound thread gives whole pieces of 20 ms, whatever the size of what it receives', () => {
    interface Capture { port: { postMessage: (piece: Float32Array) => void }; process: (inputs: Float32Array[][]) => boolean }
    let Made: (new () => Capture) | null = null
    class Base {
      port = { postMessage: (piece: Float32Array) => pieces.push(piece.slice()) }
    }
    const pieces: Float32Array[] = []
    const file = readFileSync(join(FRONTEND, 'public', 'voice-capture.js'), 'utf-8')
    const run = new Function('AudioWorkletProcessor', 'registerProcessor', 'sampleRate', file)
    run(Base, (name: string, made: new () => Capture) => {
      expect(name).toBe('voice-capture')
      Made = made
    }, 16_000)
    const capture = new Made!()
    for (let block = 0; block < 10; block += 1) {
      expect(capture.process([[Float32Array.from({ length: 128 }, (_, i) => block * 128 + i)]])).toBe(true)
    }
    expect(capture.process([[]])).toBe(true)   // nothing plugged in: it goes on
    expect(pieces).toHaveLength(4)
    expect(pieces.flatMap((piece) => [...piece])).toEqual(Array.from({ length: 1280 }, (_, i) => i))
  })
})

// --- the loudspeakers --------------------------------------------------------------------------------------------

class FakeAudio {
  static made: FakeAudio[] = []
  static refusal: Error | null = null
  static slow = false   // the browser takes its time before the first sound
  src: string
  paused = true
  currentTime = 0
  started: () => void = () => {}
  onended: (() => void) | null = null
  onerror: (() => void) | null = null
  constructor(src: string) {
    this.src = src
    FakeAudio.made.push(this)
  }
  play() {
    if (FakeAudio.refusal) return Promise.reject(FakeAudio.refusal)
    return new Promise<void>((resolve, reject) => {
      this.started = () => {
        this.paused = false
        resolve()
      }
      this.interrupted = () => reject(new DOMException('', 'AbortError'))
      if (!FakeAudio.slow) this.started()
    })
  }
  interrupted: () => void = () => {}
  pause() {
    if (this.paused) this.interrupted()
    this.paused = true
  }
  removeAttribute() {
    this.src = ''
  }
  load() {}
  end() {
    this.paused = true
    this.onended?.()
  }
}

describe('the sentences of an answer', () => {
  let asked: string[]
  let refuse: Record<string, string>
  let spokenAs: Record<string, string[]>
  let events: string[]
  let queue: SpeechQueue

  beforeEach(() => {
    asked = []
    refuse = {}
    spokenAs = {}
    events = []
    FakeAudio.made = []
    FakeAudio.refusal = null
    FakeAudio.slow = false
    vi.stubGlobal('Audio', FakeAudio)
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (_url, init) => {
      const { text } = JSON.parse(String(init!.body)) as { text: string }
      asked.push(text)
      const code = refuse[text]
      return new Response(JSON.stringify(code ? { error: { code, message: 'x' } }
        : { audio: btoa(text), format: 'wav', mime_type: 'audio/wav', voice: 'v', duration_ms: 1, stub: text === 'Faux.',
          timings: (spokenAs[text] ?? [text]).map((part) => ({ text: part, start_ms: 0, end_ms: 1 })) }),
      { status: code ? 503 : 200, headers: { 'Content-Type': 'application/json' } })
    })
    queue = new SpeechQueue({
      onSound: (stub) => events.push(stub ? 'faux son' : 'son'),
      onEnd: () => events.push('fin'),
      onProblem: (problem) => events.push(problem),
    })
  })

  const words = (audio: FakeAudio) => atob(audio.src.split(',')[1] ?? '')
  const sounds = async (count: number) => {
    await waitFor(() => expect(FakeAudio.made).toHaveLength(count))
    await waitFor(() => expect(FakeAudio.made[count - 1].paused).toBe(false))
    return FakeAudio.made[count - 1]
  }

  test('one after the other, in order, two asked at a time, and the end is told once', async () => {
    for (const sentence of ['Un.', 'Deux.', 'Trois.']) queue.add(sentence)
    expect(asked).toEqual(['Un.', 'Deux.'])
    expect(words(await sounds(1))).toBe('Un.')
    expect([queue.speaking, queue.said.split('\n')[0].trim()]).toEqual([true, 'Un.'])
    FakeAudio.made[0].end()
    expect(words(await sounds(2))).toBe('Deux.')
    expect(asked).toEqual(['Un.', 'Deux.', 'Trois.'])
    FakeAudio.made[1].end()
    ;(await sounds(3)).end()
    await waitFor(() => expect(queue.speaking).toBe(false))
    expect(events).toEqual(['son', 'son', 'son'])   // the answer may go on
    queue.close()
    expect(events.at(-1)).toBe('fin')
    expect(queue.said.split('\n')[0].trim()).toBe('Un. Deux. Trois.')
  })

  test('what it has said is known as in the answer, and as it was pronounced', async () => {
    spokenAs = { 'Votre BFR monte.': ['Votre besoin en fonds', 'de roulement monte.'] }
    queue.add('Votre BFR monte.')
    await sounds(1)
    expect(queue.said).toContain('Votre BFR monte.')
    expect(queue.said).toContain('Votre besoin en fonds de roulement monte.')
  })

  test('a sentence that comes after a silence is spoken too', async () => {
    queue.add('Un.')
    ;(await sounds(1)).end()
    await waitFor(() => expect(queue.speaking).toBe(false))
    queue.add('Deux.')
    queue.close()
    ;(await sounds(2)).end()
    await waitFor(() => expect(events).toEqual(['son', 'son', 'fin']))
  })

  test('held and taken back: the same sentence, a little before', async () => {
    queue.add('Un.')
    queue.add('Deux.')
    const first = await sounds(1)
    first.currentTime = 2
    queue.pause()
    expect([first.paused, queue.speaking]).toEqual([true, false])
    queue.resume()
    await waitFor(() => expect(first.paused).toBe(false))
    expect(first.currentTime).toBeCloseTo(1.6)
    expect(FakeAudio.made).toHaveLength(1)
    first.end()
    expect(words(await sounds(2))).toBe('Deux.')
  })

  test('held before the first sound: nothing is heard until it is taken back', async () => {
    queue.pause()
    queue.add('Un.')
    await waitFor(() => expect(FakeAudio.made).toHaveLength(1))
    expect(FakeAudio.made[0].paused).toBe(true)
    queue.resume()
    await sounds(1)
    expect(events).toEqual(['son'])
  })

  test('held while the browser prepares the sound: not a failure', async () => {
    FakeAudio.slow = true
    queue.add('Un.')
    await waitFor(() => expect(FakeAudio.made).toHaveLength(1))
    queue.pause()
    await new Promise((resolve) => setTimeout(resolve, 0))
    expect(events).toEqual([])
    FakeAudio.slow = false
    queue.resume()
    await sounds(1)
    expect(events).toEqual(['son'])
  })

  test('stopped: silent for good, and nothing more is asked nor told', async () => {
    queue.add('Un.')
    queue.add('Deux.')
    const first = await sounds(1)
    queue.stop()
    expect([first.paused, first.src, queue.speaking]).toEqual([true, '', false])
    queue.add('Trois.')
    queue.resume()
    queue.close()
    await new Promise((resolve) => setTimeout(resolve, 0))
    expect(asked).toEqual(['Un.', 'Deux.'])
    expect([FakeAudio.made.length, events]).toEqual([1, ['son']])
  })

  test('a sentence that cannot be said: told when its turn comes, and the rest is not said', async () => {
    refuse = { 'Deux.': 'timeout' }
    for (const sentence of ['Un.', 'Deux.', 'Trois.']) queue.add(sentence)
    const first = await sounds(1)
    expect(events).toEqual(['son'])
    first.end()
    await waitFor(() => expect(events).toEqual(['son', 'timeout']))
    expect(FakeAudio.made).toHaveLength(1)
  })

  test('a sound that the browser refuses, or cannot play', async () => {
    FakeAudio.refusal = Object.assign(new Error('x'), { name: 'NotAllowedError' })
    queue.add('Un.')
    await waitFor(() => expect(events).toEqual(['blocked']))
  })

  test('the fixed sound of the development mode is told', async () => {
    queue.add('Faux.')
    await sounds(1)
    expect(events).toEqual(['faux son'])
  })
})
