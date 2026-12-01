import type { Result } from '../types'

const PROBLEM_EVENTS = new Set(['erreur', 'bloqué'])
const numbers = new Intl.NumberFormat('fr-FR')

export function Trace({ result }: { result: Result }) {
  const steps = result.trace
  return (
    <details className="trace">
      <summary>
        <span className="trace__title">Trace des agents et des outils</span>
        <span className="trace__summary">
          {steps.length} étapes, {result.llm_calls} appels au modèle, {numbers.format(result.total_tokens)} tokens
        </span>
      </summary>
      {steps.length === 0 ? (
        <p className="muted">Aucune étape enregistrée.</p>
      ) : (
        <>
          <p className="muted trace__note">
            Dans l'ordre. Chaque ligne est écrite à la fin de son appel : un agent apparaît après ses outils.
          </p>
          <div className="trace__scroll">
            <table className="trace__table">
              <thead>
                <tr>
                  <th scope="col">N°</th>
                  <th scope="col">Agent</th>
                  <th scope="col">Outil</th>
                  <th scope="col">Événement</th>
                  <th scope="col">Arguments</th>
                  <th scope="col" className="num">Durée</th>
                </tr>
              </thead>
              <tbody>
                {steps.map((step) => (
                  <tr key={step.number} className={PROBLEM_EVENTS.has(step.event) ? 'is-problem' : undefined}>
                    <td className="num">{step.number}</td>
                    <td>{step.agent}</td>
                    <td className="mono">{step.tool}</td>
                    <td>{step.event}</td>
                    <td className="mono trace__args">{step.arguments}</td>
                    <td className="num">{numbers.format(step.duration_ms)} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </details>
  )
}
