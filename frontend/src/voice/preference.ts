// « Voice answers »: chosen in the chat panel (VOI-05), kept for the next visit, read when a question is sent.
// A spoken question asks the model for a short answer that can be read aloud (`spoken`, CTR-04 and VOI-04).

const STORAGE_KEY = 'echo.voiceAnswers'

// Storage can be missing or refused (private mode, blocked cookies): off then, no error
export function voiceAnswersOn(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === 'on'
  } catch {
    return false
  }
}

export function keepVoiceAnswers(on: boolean): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, on ? 'on' : 'off')
  } catch {
    // Not kept after a reload: the choice still works for this visit
  }
}
