// The live conversation in the chat panel (VOI-06): the button that starts and ends it, what Echo is doing and, with ?debug=1
// only, how long the last answer took. The microphone, the voice and their rules are in voice/conversation.ts.

import { debugMode } from '../debugMode'
import { useT } from '../i18n/useT'
import type { Durations } from '../voice/conversation'
import type { LiveConversation } from '../voice/useConversation'
import './conversation.css'

function WaveIcon() {
  return (
    <svg viewBox="0 0 24 24" width="17" height="17" fill="none" aria-hidden="true" focusable="false">
      <path d="M4 10.5v3M8 7.5v9M12 4.5v15M16 7.5v9M20 10.5v3" stroke="currentColor" strokeLinecap="round" strokeWidth="1.8" />
    </svg>
  )
}

function DurationsLine({ durations }: { durations: Durations }) {
  const { t } = useT()
  const seconds = (ms: number) => t.conversation.seconds((ms / 1000).toLocaleString(t.locale,
    { minimumFractionDigits: 1, maximumFractionDigits: 1 }))
  const { text } = durations   // null: the question was typed
  const steps = (['wait', 'answer', 'voice'] as const).filter((step) => step !== 'wait' || text !== null)
    .map((step) => `${t.conversation.steps[step]} ${seconds(durations[step])}`)
  return (
    <p className="conversation__durations">
      {t.conversation.durations(seconds(durations.total), steps.join(', '))}
      {text !== null && ` ${t.conversation.dictation(seconds(text))}`}
    </p>
  )
}

export function ConversationBar({ live, disabled }: { live: LiveConversation; disabled: boolean }) {
  const { t } = useT()
  const { phase, problem } = live
  const speaking = phase === 'speaking'
  const words = problem?.problem === 'blocked' ? t.conversation.blocked
    : problem?.from === 'voice' ? t.readAloud.problems[problem.problem]
      : problem?.problem === 'unsupported' ? t.conversation.unsupported : problem && t.dictation.problems[problem.problem]
  return (
    <section className={`conversation${live.on ? ' is-on' : ''}`} aria-label={t.conversation.label}>
      {phase !== 'off' && (
        <div className="conversation__state">
          <span className={`conversation__dot is-${phase}`} aria-hidden="true" />
          {/* Not announced: a screen reader would speak over Echo, and into the microphone */}
          <p>{speaking && !live.interruptible ? t.conversation.phase.speakingAlone : t.conversation.phase[phase]}</p>
        </div>
      )}
      <div className="conversation__live" aria-live="polite">
        {live.note && <p className="conversation__note">{t.conversation.notes[live.note]}</p>}
        {live.stub && <p className="conversation__note">{t.conversation.stub}</p>}
      </div>
      {words && <p className="conversation__problem" role="alert">{words}</p>}
      {/* One of them at a time: the thread needs the room */}
      {live.on && !live.note && !words && (live.durations && debugMode() ? <DurationsLine durations={live.durations} />
        : <p className="muted">{t.conversation.onNote}</p>)}
      <div className="conversation__buttons">
        <button type="button" className="conversation__button" disabled={disabled} title={live.on ? undefined : t.conversation.startNote}
          onKeyDown={(event) => event.repeat && event.key === 'Enter' && event.preventDefault()}
          onClick={(event) => {
            // The second click of two, like the Enter key held down, would undo the first one
            if (event.detail > 1) return
            if (live.on) live.end()
            else live.start()
          }}>
          {!live.on && <WaveIcon />}
          {live.on ? t.conversation.end : t.conversation.start}
        </button>
        {/* Always there, so that nothing moves under a finger. Not `disabled`: the keyboard would lose its place */}
        {live.on && (
          <button type="button" className="conversation__hush" aria-disabled={!speaking} onClick={speaking ? live.hush : undefined}>
            {t.conversation.interrupt}
          </button>
        )}
      </div>
    </section>
  )
}
