// The decision bar: under the note, never over it (layout.css). It changes state once the
// decision is taken: approved, it offers the report; rejected, it says no report is made.

import { REPORT_URL } from '../api'
import { argumentsLine } from '../format'
import type { PendingAction, Result } from '../types'

const TOOL_LABEL: Record<string, string> = { exporter_rapport: 'Rapport' }

// « synthese » → « Synthèse »: the step that asked, kept for traceability
const AGENT_LABEL: Record<string, string> = {
  synthese: 'Synthèse',
  bilan: 'Bilan',
  interne: 'Interne',
  benchmark: 'Benchmark',
  orchestrateur: 'Orchestrateur',
}

interface Props {
  result: Result
  locked: boolean
  visas: Record<number, string>
  onDecide: (index: number, decision: 'approve' | 'reject') => void
}

function ClockIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </svg>
  )
}

function DecisionRow({ action, result, locked, visa, onDecide }: {
  action: PendingAction
  result: Result
  locked: boolean
  visa: string | undefined
  onDecide: Props['onDecide']
}) {
  const label = TOOL_LABEL[action.tool] ?? action.tool
  const titleId = `decision-${action.index}`
  const args = argumentsLine(action.arguments)
  const detail = `Demandé par l’étape ${AGENT_LABEL[action.agent] ?? action.agent} · ${args}.`
  const at = visa ? ` à ${visa}` : ''

  if (action.status === 'en attente') {
    return (
      <li className="decision__row decision__row--pending" aria-labelledby={titleId}>
        <span className="decision__icon"><ClockIcon /></span>
        <p className="decision__text">
          <strong id={titleId}>Votre accord est requis pour générer le rapport</strong>
          <span>{detail} Le rapport n’est créé qu’après votre accord.</span>
        </p>
        <div className="decision__buttons">
          <button type="button" className="button" disabled={locked} onClick={() => onDecide(action.index, 'reject')}>
            Refuser
          </button>
          <button type="button" className="button button--primary" disabled={locked}
            onClick={() => onDecide(action.index, 'approve')}>
            Approuver et générer
          </button>
        </div>
      </li>
    )
  }

  if (action.status === 'approuvée') {
    return (
      <li className="decision__row decision__row--ok" aria-labelledby={titleId}>
        <p className="visa visa--ok" role="status">Approuvé{at}</p>
        <p className="decision__text">
          <strong id={titleId}>{label} approuvé</strong>
          <span>{detail}</span>
        </p>
        {result.report_available ? (
          <a className="button button--primary" href={REPORT_URL} download>
            Télécharger le rapport (Markdown)
          </a>
        ) : (
          <span className="muted small">Rapport pas encore disponible.</span>
        )}
      </li>
    )
  }

  return (
    <li className="decision__row decision__row--no" aria-labelledby={titleId}>
      <p className="visa visa--no" role="status">Refusé{at}</p>
      <p className="decision__text">
        <strong id={titleId}>{label} refusé : aucun rapport n’est créé</strong>
        <span>{detail}</span>
      </p>
    </li>
  )
}

export function Validation({ result, locked, visas, onDecide }: Props) {
  if (result.pending.length === 0) return null
  const waiting = result.pending.some((a) => a.status === 'en attente')
  return (
    <section className={`decision${waiting ? ' decision--waiting' : ''}`} aria-labelledby="decision-title">
      <h2 id="decision-title" className="visually-hidden">Votre validation</h2>
      <ul className="decision__list">
        {result.pending.map((action) => (
          <DecisionRow key={action.index} action={action} result={result} locked={locked}
            visa={visas[action.index]} onDecide={onDecide} />
        ))}
      </ul>
    </section>
  )
}
