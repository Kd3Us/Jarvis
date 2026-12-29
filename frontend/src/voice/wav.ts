// The sentence given to POST /api/voice/transcribe by the live conversation (VOI-06): pieces of sound -> a WAV of 16 kHz,
// one channel, 16 bits, about 32 KB per second. In memory only.

export const SPEECH_RATE = 16_000
const HEADER = 44

// A sound card gives 48 or 44.1 kHz when the browser cannot do it itself: each new sample is the mean of those it covers
export function toSpeechRate(samples: Float32Array, rate: number): Float32Array {
  if (rate === SPEECH_RATE) return samples
  const step = rate / SPEECH_RATE
  return Float32Array.from({ length: Math.floor(samples.length / step + 1e-6) }, (_, i) => {
    const [from, to] = [i * step, Math.min((i + 1) * step, samples.length)]
    let sum = 0
    for (let at = Math.floor(from); at < to; at += 1) sum += samples[at] * (Math.min(at + 1, to) - Math.max(at, from))
    return sum / (to - from)
  })
}

export function wavOf(pieces: Float32Array[], rate: number): Blob {
  const parts = pieces.map((piece) => toSpeechRate(piece, rate))
  const length = parts.reduce((sum, part) => sum + part.length, 0) * 2
  const view = new DataView(new ArrayBuffer(HEADER + length))
  const text = (at: number, letters: string) => [...letters].forEach((letter, i) => view.setUint8(at + i, letter.charCodeAt(0)))
  text(0, 'RIFF')
  view.setUint32(4, HEADER - 8 + length, true)
  text(8, 'WAVEfmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)    // PCM
  view.setUint16(22, 1, true)
  view.setUint32(24, SPEECH_RATE, true)
  view.setUint32(28, SPEECH_RATE * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  text(36, 'data')
  view.setUint32(40, length, true)
  let at = HEADER
  for (const part of parts) {
    for (const sample of part) {
      view.setInt16(at, Math.max(-1, Math.min(1, sample)) * 0x7fff, true)
      at += 2
    }
  }
  return new Blob([view.buffer], { type: 'audio/wav' })
}
