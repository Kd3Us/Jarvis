// « Voice answers »: chosen in the chat panel (VOI-05), kept for the next visit, read when a question is sent.
// A spoken question asks the model for a short answer that can be read aloud (`spoken`, CTR-04 and VOI-04).

const STORAGE_KEY = 'echo.voiceAnswers'

// The choice of this visit when the browser refuses to keep it (private mode, blocked cookies), else null
let refused: boolean | null = null

export function voiceAnswersOn(): boolean {
  if (refused !== null) return refused
  try {
    return window.localStorage.getItem(STORAGE_KEY) === 'on'
  } catch {
    return false
  }
}

export function keepVoiceAnswers(on: boolean): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, on ? 'on' : 'off')
    refused = null
  } catch {
    refused = on
  }
}
