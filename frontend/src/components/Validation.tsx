// The decision bar: under the note, never over it (layout.css). It changes state once the
// decision is taken: approved, it offers the report; rejected, it says no report is made.

import { REPORT_URL } from '../api'
import { argumentsLine } from '../format'
import { useT } from '../i18n/useT'
import type { PendingAction } from '../types'

interface Props {
  // v1 statuses, also for a v2 result (report/model.ts)
  pending: PendingAction[]
  reportAvailable: boolean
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

function DecisionRow({ action, reportAvailable, locked, visa, onDecide }: {
  action: PendingAction
  reportAvailable: boolean
  locked: boolean
  visa: string | undefined
  onDecide: Props['onDecide']
}) {
  const { t } = useT()
  const label = t.validation.toolLabel[action.tool] ?? action.tool
  const titleId = `decision-${action.index}`
  const args = argumentsLine(action.arguments, t)
  // « synthese » → « Synthesis »: the step that asked, kept for traceability
  const step = t.validation.agentLabel[action.agent] ?? action.agent
  // The arguments are written by the model (French), the rest is ours
  const detail = (
    <>
      {t.validation.requestedBy(step)} · <span lang={args.fromServer ? 'fr' : undefined}>{args.text}</span>.
    </>
  )
  const at = visa ? t.validation.at(visa) : ''

  if (action.status === 'en attente') {
    return (
      <li className="decision__row decision__row--pending" aria-labelledby={titleId}>
        <span className="decision__icon"><ClockIcon /></span>
        <p className="decision__text">
          <strong id={titleId}>{t.validation.pendingTitle}</strong>
          <span>{detail} {t.validation.pendingNote}</span>
        </p>
        <div className="decision__buttons">
          <button type="button" className="button" disabled={locked} onClick={() => onDecide(action.index, 'reject')}>
            {t.validation.reject}
          </button>
          <button type="button" className="button button--primary" disabled={locked}
            onClick={() => onDecide(action.index, 'approve')}>
            {t.validation.approve}
          </button>
        </div>
      </li>
    )
  }

  if (action.status === 'approuvée') {
    return (
      <li className="decision__row decision__row--ok" aria-labelledby={titleId}>
        <p className="visa visa--ok" role="status">{t.validation.approved}{at}</p>
        <p className="decision__text">
          <strong id={titleId}>{t.validation.approvedTitle(label)}</strong>
          <span>{detail}</span>
        </p>
        {reportAvailable ? (
          <a className="button button--primary" href={REPORT_URL} download>
            {t.validation.download}
          </a>
        ) : (
          <span className="muted small">{t.validation.notYet}</span>
        )}
      </li>
    )
  }

  return (
    <li className="decision__row decision__row--no" aria-labelledby={titleId}>
      <p className="visa visa--no" role="status">{t.validation.rejected}{at}</p>
      <p className="decision__text">
        <strong id={titleId}>{t.validation.rejectedTitle(label)}</strong>
        <span>{detail}</span>
      </p>
    </li>
  )
}

export function Validation({ pending, reportAvailable, locked, visas, onDecide }: Props) {
  const { t } = useT()
  if (pending.length === 0) return null
  const waiting = pending.some((a) => a.status === 'en attente')
  return (
    <section className={`decision${waiting ? ' decision--waiting' : ''}`} aria-labelledby="decision-title">
      <h2 id="decision-title" className="visually-hidden">{t.validation.heading}</h2>
      <ul className="decision__list">
        {pending.map((action) => (
          <DecisionRow key={action.index} action={action} reportAvailable={reportAvailable} locked={locked}
            visa={visas[action.index]} onDecide={onDecide} />
        ))}
      </ul>
    </section>
  )
}
