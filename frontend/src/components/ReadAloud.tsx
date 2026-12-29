// The answers of the chat read aloud (VOI-05): the button of each answer, and the bar at the bottom of the panel.
// The player and the calls are in voice/useReadAloud.ts.

import { useT } from '../i18n/useT'
import type { ReadAloud } from '../voice/useReadAloud'
import './read-aloud.css'

function SpeakerIcon() {
  return (
    <svg viewBox="0 0 24 24" width="15" height="15" fill="none" aria-hidden="true" focusable="false">
      <path d="M4.5 9.75v4.5h3l4 3.5v-11.5l-4 3.5z" stroke="currentColor" strokeLinejoin="round" strokeWidth="1.5" />
      <path d="M15 9.25a4 4 0 0 1 0 5.5M17.5 6.75a7.5 7.5 0 0 1 0 10.5" stroke="currentColor" strokeLinecap="round"
        strokeWidth="1.5" />
    </svg>
  )
}

function StopIcon() {
  return (
    <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true" focusable="false">
      <rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor" />
    </svg>
  )
}

// Below each answer. What the voice is doing is told in VoiceBar: the end of the thread can be out of sight
export function ReadButton({ voice, at, text }: { voice: ReadAloud; at: number; text: string }) {
  const { t } = useT()
  const running = voice.reading?.at === at && voice.reading.state !== 'problem'
  return (
    <button
      type="button"
      className={`read-aloud__button${running ? ' is-running' : ''}`}
      aria-label={running ? t.readAloud.stop : t.readAloud.listen}
      onClick={() => (running ? voice.stop() : voice.play(at, text))}
    >
      {running ? <StopIcon /> : <SpeakerIcon />}
      <span aria-hidden="true">{running ? t.readAloud.stopShort : t.readAloud.listenShort}</span>
    </button>
  )
}

// At the bottom of the panel, always visible: what the voice is doing, a way to stop it, the switch
export function VoiceBar({ voice }: { voice: ReadAloud }) {
  const { t } = useT()
  const { reading } = voice
  return (
    <div className="voice-bar">
      {reading && reading.state !== 'problem' && (
        <div className="voice-bar__running">
          {/* Not announced to a screen reader while the voice speaks: they would talk at the same time */}
          <p role={reading.state === 'preparing' ? 'status' : undefined}>
            {reading.state === 'preparing' ? t.readAloud.preparing : t.readAloud.speaking}
          </p>
          <button type="button" className="read-aloud__button is-running" onClick={voice.stop}>
            <StopIcon />
            {t.readAloud.stop}
          </button>
        </div>
      )}
      {reading?.state === 'problem' && (
        <p className="voice-bar__problem" role="alert">{t.readAloud.problems[reading.problem]}</p>
      )}
      {voice.stub && <p className="voice-bar__stub">{t.readAloud.stub}</p>}
      <div className="voice-bar__switch">
        <label>
          <input type="checkbox" role="switch" checked={voice.on} aria-describedby="voice-answers-note"
            onChange={(event) => voice.setOn(event.target.checked)} />
          {t.readAloud.toggle}
        </label>
        <p id="voice-answers-note" className="small muted">{t.readAloud.toggleNote}</p>
      </div>
    </div>
  )
}
