import { REPORT_URL } from '../api'
import type { Result } from '../types'

const TOOL_LABEL: Record<string, string> = { exporter_rapport: 'Export du rapport' }

interface Props {
  result: Result
  locked: boolean
  visas: Record<number, string>
  onDecide: (index: number, decision: 'approve' | 'reject') => void
}

export function Validation({ result, locked, visas, onDecide }: Props) {
  if (result.pending.length === 0) return null
  return (
    <section className="rail__section" aria-labelledby="validation-title">
      <h2 id="validation-title" className="rail__title">Validation humaine</h2>
      <ul className="pending">
        {result.pending.map((action) => (
          <li key={action.index} className="pending__item">
            <p className="pending__what">{TOOL_LABEL[action.tool] ?? action.tool}</p>
            <p className="pending__detail">
              Demandé par l'agent {action.agent}. <span className="mono">{action.arguments}</span>
            </p>
            {action.status === 'en attente' ? (
              <div className="pending__buttons">
                <button type="button" className="button button--primary" disabled={locked}
                  onClick={() => onDecide(action.index, 'approve')}>
                  Approuver
                </button>
                <button type="button" className="button" disabled={locked}
                  onClick={() => onDecide(action.index, 'reject')}>
                  Refuser
                </button>
              </div>
            ) : (
              <p className={`visa visa--${action.status === 'approuvée' ? 'ok' : 'no'}`} role="status">
                {action.status === 'approuvée' ? 'Approuvé' : 'Refusé'}
                {visas[action.index] && <span className="visa__time"> à {visas[action.index]}</span>}
              </p>
            )}
          </li>
        ))}
      </ul>
      {result.report_available ? (
        <a className="button button--primary button--block" href={REPORT_URL} download>
          Télécharger le rapport (Markdown)
        </a>
      ) : (
        <p className="muted small">Le rapport se télécharge une fois l'export approuvé.</p>
      )}
    </section>
  )
}
