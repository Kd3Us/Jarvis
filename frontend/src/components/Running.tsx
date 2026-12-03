import { useT } from '../i18n/useT'
import { currentPhrase, finishedSteps } from '../narration'
import type { View } from '../types'

function clock(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds))
  const minutes = Math.floor(total / 60)
  return `${minutes} min ${String(total % 60).padStart(2, '0')} s`
}

export function RunningHero({ view }: { view: View }) {
  const { t } = useT()
  return (
    <div className="hero hero--welcome">
      {/* 1. Title, in the same style as the welcome screen */}
      <div>
        <p className="kicker">
          <span className="kicker__dot kicker__dot--live" aria-hidden="true" />
          {t.running.kicker}
        </p>
        <h1 className="hero__title hero__title--big">
          {t.running.title}
          <span className="hero__accent">{t.running.titleAccent}</span>
        </h1>
        <p className="hero__lead">{t.running.lead}</p>
      </div>

      {/* 2. Stopwatch and document, in the right-hand box */}
      <aside className="method method--clock hero__aside">
        <p className="method__label">{t.running.elapsed}</p>
        <p className="running__clock">{clock(view.elapsed_s)}</p>
        {view.document && (
          <p className="running__doc">
            {t.running.document} <strong>{view.document.name}</strong>
          </p>
        )}
      </aside>
    </div>
  )
}

export function Running({ view }: { view: View }) {
  const { t } = useT()
  const phrase = currentPhrase(view.progress, t)
  const done = finishedSteps(view.progress, t)
  return (
    <section className="running" aria-labelledby="running-title">
      <div className="sheet">
        {/* 1. Card header */}
        <div className="sheet__head">
          <div className="sheet__step">
            <span className="sheet__num">{t.running.step}</span>
            <h2 id="running-title" className="sheet__name">{t.running.heading}</h2>
          </div>
          <p className="sheet__tag running__live">
            <span className="running__pulse" aria-hidden="true" />
            {t.running.live}
          </p>
        </div>

        {/* 2. What Jarvis is doing now, from the last real event of the API */}
        <div className="running__now">
          <span className="running__spinner" aria-hidden="true" />
          <div>
            <p className="running__label">{t.running.now}</p>
            <p className="running__text running__text--big" aria-live="polite">{phrase}</p>
          </div>
          <span className="running__bar" aria-hidden="true" />
        </div>

        {/* 3. The finished steps, in order */}
        {done.length > 0 && (
          <ol className="running__agents" aria-label={t.running.doneLabel}>
            {done.map((label) => (
              <li key={label} className="running__row">
                <span className="running__check" aria-hidden="true">✓</span>
                <span className="running__agent">{label}</span>
                <span className="visually-hidden">{t.running.doneSuffix}</span>
              </li>
            ))}
          </ol>
        )}
      </div>
    </section>
  )
}
