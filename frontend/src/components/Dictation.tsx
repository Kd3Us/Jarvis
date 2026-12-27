// Dictation of a question in the chat panel (VOI-02): the microphone button, placed in the box of the field, and
// what it is doing, above the field. The state and the microphone are in voice/useDictation.ts.

import { useT } from '../i18n/useT'
import { MAX_RECORDING_S } from '../voice/recording'
import type { Dictation } from '../voice/useDictation'
import './dictation.css'

function MicIcon() {
  return (
    <svg viewBox="0 0 24 24" width="17" height="17" fill="none" aria-hidden="true" focusable="false">
      <rect x="9" y="3.5" width="6" height="11" rx="3" stroke="currentColor" strokeWidth="1.5" />
      <path d="M5.75 11.5a6.25 6.25 0 0 0 12.5 0M12 17.75v2.75" stroke="currentColor" strokeLinecap="round"
        strokeWidth="1.5" />
    </svg>
  )
}

function StopIcon() {
  return (
    <svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true" focusable="false">
      <rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor" />
    </svg>
  )
}

export function MicButton({ dictation, disabled }: { dictation: Dictation; disabled: boolean }) {
  const { t } = useT()
  const recording = dictation.phase === 'recording'
  const waiting = dictation.phase === 'asking' || dictation.phase === 'transcribing'
  return (
    <button
      type="button"
      className={`dictation__mic${recording ? ' is-recording' : ''}`}
      aria-label={recording ? t.dictation.stop : t.dictation.start}
      title={recording ? t.dictation.stop : t.dictation.start}
      disabled={disabled}
      aria-disabled={waiting}
      onClick={recording ? dictation.stop : dictation.start}
    >
      {recording ? <StopIcon /> : <MicIcon />}
    </button>
  )
}

export function DictationStatus({ dictation, onCancel }: { dictation: Dictation; onCancel: () => void }) {
  const { t } = useT()
  const { phase, seconds, result } = dictation
  const problem = result?.kind === 'problem' ? result.problem : null
  return (
    <>
      {/* Always in the page: a live region that arrives together with its text is often not read */}
      <div className="dictation__live" aria-live="polite">
        {phase !== 'idle' && (
          <div className="dictation__status">
            {phase === 'recording' && <span className="dictation__dot" aria-hidden="true" />}
            <div className="dictation__text">
              {/* The seconds change every second: shown, not read aloud each time */}
              <p>
                {phase === 'asking' ? t.dictation.asking : phase === 'recording' ? t.dictation.recording
                  : t.dictation.transcribing}
              </p>
              {phase === 'recording' && (
                <p className="small muted" aria-live="off">
                  <span className="dictation__time">{t.dictation.time(seconds, MAX_RECORDING_S)}</span>
                  {' '}{t.dictation.recordingNote}
                </p>
              )}
            </div>
            <button type="button" className="dictation__cancel" onClick={() => {
              dictation.cancel()
              onCancel()
            }}>{t.dictation.cancel}</button>
          </div>
        )}
        {result?.kind === 'added' && (
          <div className="dictation__added small">
            <p>{t.dictation.added}</p>
            {result.stub && <p className="dictation__stub">{t.dictation.stub}</p>}
          </div>
        )}
      </div>
      {problem && (
        <div className="notice notice--error" role="alert">
          <p className="small">{t.dictation.problems[problem]}</p>
        </div>
      )}
    </>
  )
}
