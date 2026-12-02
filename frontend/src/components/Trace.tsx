import { argumentsLine, plural } from '../format'
import type { Result } from '../types'

const PROBLEM_EVENTS = new Set(['erreur', 'bloqué'])
const WAITING_EVENTS = new Set(['en attente'])
const numbers = new Intl.NumberFormat('fr-FR')

function eventClass(event: string): string {
  if (PROBLEM_EVENTS.has(event)) return 'event event--bad'
  if (WAITING_EVENTS.has(event)) return 'event event--wait'
  return 'event'
}

// « Détails techniques », shown only with ?debug=1 (Results.tsx), closed by default (a native
// <details>: keyboard and screen readers handle it). It holds the trace and the tool errors,
// even those the agents got past.
export function Trace({ result }: { result: Result }) {
  const steps = result.trace
  const problems = steps.filter((s) => PROBLEM_EVENTS.has(s.event)).length
  return (
    <details className="trace">
      <summary>
        <span className="trace__title">Détails techniques</span>
        <span className="trace__summary">
          {plural(steps.length, 'étape', 'étapes')}, {plural(result.llm_calls, 'appel', 'appels')} au modèle,{' '}
          {numbers.format(result.total_tokens)} token{result.total_tokens > 1 ? 's' : ''}
        </span>
        {problems > 0 && (
          <span className="trace__problems">{plural(problems, 'étape en erreur', 'étapes en erreur')}</span>
        )}
        <span className="trace__toggle" aria-hidden="true" />
      </summary>
      <h3 className="trace__heading">Trace des agents et des outils</h3>
      {result.trace_problems.length > 0 && (
        <div className="notice notice--warning trace__errors">
          <p className="notice__title">Erreurs dans la trace</p>
          <ul>
            {result.trace_problems.map((problem, i) => (
              <li key={i}>{problem}</li>
            ))}
          </ul>
        </div>
      )}
      {steps.length === 0 ? (
        <p className="muted trace__note">Aucune étape enregistrée.</p>
      ) : (
        <>
          <p className="muted small trace__note">
            Dans l’ordre. Chaque ligne est écrite à la fin de son appel : un agent apparaît après ses outils.
          </p>
          <div className="trace__scroll">
            <table className="trace__table">
              <thead>
                <tr>
                  <th scope="col" className="num">N°</th>
                  <th scope="col">Agent</th>
                  <th scope="col">Outil</th>
                  <th scope="col">Événement</th>
                  <th scope="col">Paramètres</th>
                  <th scope="col" className="num">Durée</th>
                </tr>
              </thead>
              <tbody>
                {steps.map((step) => (
                  <tr key={step.number} className={PROBLEM_EVENTS.has(step.event) ? 'is-problem' : undefined}>
                    <td className="num">{step.number}</td>
                    <td>{step.agent}</td>
                    <td className="mono">{step.tool}</td>
                    <td><span className={eventClass(step.event)}>{step.event}</span></td>
                    <td className="trace__args">{argumentsLine(step.arguments)}</td>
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
