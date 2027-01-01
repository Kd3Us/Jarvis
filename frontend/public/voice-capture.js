// The sound of the microphone in pieces of 20 ms, given to the page while a live conversation is on (VOI-06,
// src/voice/microphone.ts). Runs on the sound thread of the browser, which only loads it as a file of its own. Keeps nothing.

class VoiceCapture extends AudioWorkletProcessor {
  constructor() {
    super()
    this.piece = new Float32Array(Math.round(sampleRate / 50))
    this.filled = 0
  }

  process([input]) {
    for (const sample of input[0] ?? []) {
      this.piece[this.filled] = sample
      this.filled += 1
      if (this.filled === this.piece.length) {
        this.port.postMessage(this.piece)   // copied by the message
        this.filled = 0
      }
    }
    return true
  }
}

registerProcessor('voice-capture', VoiceCapture)
