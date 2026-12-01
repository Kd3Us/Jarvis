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

export function Running({ view }: { view: View }) {
  const agents = byAgent(view.progress)
  const last = view.progress[view.progress.length - 1]
  return (
    <section className="running" aria-labelledby="running-title">
      <h2 id="running-title" className="page-title">Analyse en cours</h2>
      <p className="lead">
        {view.document ? `${view.document.name} : ` : ''}environ 3 minutes sur le compte Groq gratuit.
        Vous pouvez rester sur cette page, rien n'est relancé automatiquement.
      </p>
      <p className="running__clock">
        <span className="visually-hidden">Temps écoulé : </span>
        {clock(view.elapsed_s)}
      </p>
      <p className="running__now" aria-live="polite">
        {last ? `Appel n°${last.call_number} au modèle : agent ${last.agent}` : 'Lecture du document…'}
      </p>
      {agents.length > 0 && (
        <ol className="running__agents" aria-label="Agents appelés, dans l'ordre">
          {agents.map((row) => (
            <li key={row.agent} className={row.agent === last?.agent ? 'is-current' : undefined}>
              <span className="running__agent">{row.agent}</span>
              <span className="running__calls">
                {row.calls} appel{row.calls > 1 ? 's' : ''}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
