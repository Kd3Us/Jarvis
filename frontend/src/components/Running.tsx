import type { View } from '../types'

function clock(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds))
  const minutes = Math.floor(total / 60)
  return `${minutes} min ${String(total % 60).padStart(2, '0')} s`
}

// Model calls, grouped by agent in order of first appearance.
function byAgent(progress: View['progress']): { agent: string; calls: number }[] {
  const rows: { agent: string; calls: number }[] = []
  for (const step of progress) {
    const row = rows.find((r) => r.agent === step.agent)
    if (row) row.calls += 1
    else rows.push({ agent: step.agent, calls: 1 })
  }
  return rows
}

// « bilan » devient « Bilan »
function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export function RunningHero({ view }: { view: View }) {
  return (
    <div className="hero hero--welcome">
      {/* 1. Titre, dans le même style que l'accueil */}
      <div>
        <p className="kicker">
          <span className="kicker__dot kicker__dot--live" aria-hidden="true" />
          Analyse en cours
        </p>
        <h1 className="hero__title hero__title--big">
          Jarvis lit votre bilan.
          <span className="hero__accent">Encore un instant.</span>
        </h1>
        <p className="hero__lead">
          Environ 3 minutes sur le compte Groq gratuit. Vous pouvez rester sur cette page : rien n’est
          relancé automatiquement.
        </p>
      </div>

      {/* 2. Chronomètre et document, dans l'encadré de droite */}
      <aside className="method method--clock hero__aside">
        <p className="method__label">Temps écoulé</p>
        <p className="running__clock">{clock(view.elapsed_s)}</p>
        {view.document && (
          <p className="running__doc">
            Document : <strong>{view.document.name}</strong>
          </p>
        )}
      </aside>
    </div>
  )
}

export function Running({ view }: { view: View }) {
  const agents = byAgent(view.progress)
  const last = view.progress[view.progress.length - 1]
  return (
    <section className="running" aria-labelledby="running-title">
      <div className="sheet">
        {/* 1. En-tête de la carte */}
        <div className="sheet__head">
          <div className="sheet__step">
            <span className="sheet__num">ÉTAPE 02</span>
            <h2 id="running-title" className="sheet__name">Analyse par les agents</h2>
          </div>
          <p className="sheet__tag running__live">
            <span className="running__pulse" aria-hidden="true" />
            En direct
          </p>
        </div>

        {/* 2. Ce qui se passe maintenant */}
        <div className="running__now">
          <span className="running__spinner" aria-hidden="true" />
          <div>
            <p className="running__label">Étape en cours</p>
            <p className="running__text" aria-live="polite">
              {last ? `Appel n°${last.call_number} au modèle : agent ${last.agent}` : 'Lecture du document…'}
            </p>
          </div>
          <span className="running__bar" aria-hidden="true" />
        </div>

        {/* 3. Les agents appelés, dans l'ordre */}
        {agents.length > 0 && (
          <ol className="running__agents" aria-label="Agents appelés, dans l’ordre">
            {agents.map((row, i) => {
              const current = row.agent === last?.agent
              return (
                <li key={row.agent} className={`running__row${current ? ' is-current' : ''}`}
                  aria-current={current ? 'step' : undefined}>
                  <span className="running__index">{String(i + 1).padStart(2, '0')}</span>
                  <span className="running__agent">{capitalize(row.agent)}</span>
                  <span className="running__calls">
                    {row.calls} appel{row.calls > 1 ? 's' : ''} au modèle
                  </span>
                  {current && <span className="running__state">en cours</span>}
                </li>
              )
            })}
          </ol>
        )}
      </div>
    </section>
  )
}
