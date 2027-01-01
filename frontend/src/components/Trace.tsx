import { argumentsLine, plural } from '../format'
import { useT } from '../i18n/useT'
import { numberText } from '../report/format'
import type { AnyResult } from '../types'

// Event values sent by the API (French): used as keys, and shown as they are with lang="fr"
const PROBLEM_EVENTS = new Set(['erreur', 'bloqué'])
const WAITING_EVENTS = new Set(['en attente'])
// QUA-01: a step without attempt or error code (v2 fixture, older API, no error)
const NONE = '—'

function eventClass(event: string): string {
  if (PROBLEM_EVENTS.has(event)) return 'event event--bad'
  if (WAITING_EVENTS.has(event)) return 'event event--wait'
  return 'event'
}

// « Technical details », shown only with ?debug=1 (debugMode.ts), closed by default (a native
// <details>: keyboard and screen readers handle it). It holds the trace and the tool errors,
// even those the agents got past. QUA-01: each step also shows its attempt (rank since the last
// success of its tool) and its error code; the parameters are the journal summary sent by the API.
// Only the trace fields, the same in a v1 and a v2 result
export function Trace({ result }: { result: Pick<AnyResult, 'trace' | 'trace_problems' | 'llm_calls' | 'total_tokens'> }) {
  const { t } = useT()
  const number = (value: number) => numberText(value, t.locale)
  const steps = result.trace
  const problems = steps.filter((s) => PROBLEM_EVENTS.has(s.event)).length
  const columns = t.trace.columns
  return (
    <details className="trace">
      <summary>
        <span className="trace__title">{t.trace.title}</span>
        <span className="trace__summary">
          {plural(t, steps.length, t.trace.step, t.trace.steps)},{' '}
          {plural(t, result.llm_calls, t.trace.call, t.trace.calls)} {t.trace.toModel},{' '}
          {number(result.total_tokens)} {t.format.isPlural(result.total_tokens) ? t.trace.tokens : t.trace.token}
        </span>
        {problems > 0 && (
          <span className="trace__problems">{plural(t, problems, t.trace.errorStep, t.trace.errorSteps)}</span>
        )}
        <span className="trace__toggle" aria-hidden="true" />
      </summary>
      <h3 className="trace__heading">{t.trace.heading}</h3>
      {result.trace_problems.length > 0 && (
        <div className="notice notice--warning trace__errors">
          <p className="notice__title">{t.trace.errorsTitle}</p>
          <ul lang="fr">
            {result.trace_problems.map((problem, i) => (
              <li key={i}>{problem}</li>
            ))}
          </ul>
        </div>
      )}
      {steps.length === 0 ? (
        <p className="muted trace__note">{t.trace.noSteps}</p>
      ) : (
        <>
          <p className="muted small trace__note">{t.trace.note}</p>
          <div className="trace__scroll">
            <table className="trace__table">
              <thead>
                <tr>
                  <th scope="col" className="num">{columns.number}</th>
                  <th scope="col">{columns.agent}</th>
                  <th scope="col">{columns.tool}</th>
                  <th scope="col">{columns.event}</th>
                  <th scope="col">{columns.parameters}</th>
                  <th scope="col" className="num">{columns.attempt}</th>
                  <th scope="col">{columns.errorCode}</th>
                  <th scope="col" className="num">{columns.duration}</th>
                </tr>
              </thead>
              <tbody>
                {steps.map((step) => {
                  const args = argumentsLine(step.arguments, t)
                  return (
                    <tr key={step.number} className={PROBLEM_EVENTS.has(step.event) ? 'is-problem' : undefined}>
                      <td className="num">{step.number}</td>
                      <td lang="fr">{step.agent}</td>
                      <td className="mono">{step.tool}</td>
                      <td><span className={eventClass(step.event)} lang="fr">{step.event}</span></td>
                      <td className="trace__args" lang={args.fromServer ? 'fr' : undefined}>{args.text}</td>
                      <td className="num">{step.attempt === undefined ? NONE : number(step.attempt)}</td>
                      <td className="mono">{step.error_code ?? NONE}</td>
                      <td className="num">{number(step.duration_ms)} ms</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </details>
  )
}
