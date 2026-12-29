// The microphone of a live conversation (VOI-06): open from the first click to the last, given in pieces of 20 ms.
// `echoCancellation`: the browser takes the voice of Echo, which comes out of the loudspeakers, off the microphone.

import type { Microphone } from './conversation'
import { SPEECH_RATE } from './wav'

const CAPTURE = '/voice-capture.js'   // public/: the sound thread loads a file, not a module of the page

// This browser, or this address (neither https nor this computer), cannot listen. The name is read by `microphoneProblem`
const unsupported = () => new DOMException('', 'NoLiveSound')

function listenTo(stream: MediaStream, context: AudioContext, onSound: (samples: Float32Array) => void) {
  const capture = new AudioWorkletNode(context, 'voice-capture', { numberOfInputs: 1, channelCount: 1, channelCountMode: 'explicit' })
  capture.port.onmessage = ({ data }: MessageEvent<Float32Array>) => onSound(data)
  context.createMediaStreamSource(stream).connect(capture)
  capture.connect(context.destination)   // silent: a node without a listener is not run by every browser
}

// Chrome, Edge and Safari change the rate of the sound themselves. Firefox refuses: it keeps the one of the sound card
async function contextFor(stream: MediaStream, onSound: (samples: Float32Array) => void, rate?: number): Promise<AudioContext> {
  const context = new AudioContext(rate ? { sampleRate: rate } : {})
  try {
    await context.audioWorklet.addModule(CAPTURE).catch(() => Promise.reject(new Error('capture')))
    listenTo(stream, context, onSound)
    await context.resume()
    return context
  } catch (error) {
    void context.close()
    if (rate && error instanceof DOMException && error.name === 'NotSupportedError') return contextFor(stream, onSound)
    throw error
  }
}

export async function openMicrophone(onSound: (samples: Float32Array) => void, onLost: () => void): Promise<Microphone> {
  if (!navigator.mediaDevices?.getUserMedia || typeof AudioWorkletNode === 'undefined') throw unsupported()
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  })
  const release = () => stream.getTracks().forEach((track) => track.stop())
  try {
    const context = await contextFor(stream, onSound, SPEECH_RATE)
    stream.getTracks().forEach((track) => track.addEventListener('ended', onLost))   // unplugged, or taken back by the user
    return {
      rate: context.sampleRate,
      close: () => {
        release()
        void context.close()
      },
    }
  } catch (error) {
    release()
    throw error
  }
}
