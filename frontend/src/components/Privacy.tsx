// QUA-05: what happens to the data, said before the upload. The delay and the names of the services come from
// GET /api/privacy; without it the notice still says that the text leaves the computer. Details: docs/PRIVACY.md.

import { useEffect, useState } from 'react'
import { getPrivacy } from '../api'
import { useT } from '../i18n/useT'
import type { PrivacyFacts } from '../types'
import './privacy.css'

const PROMISED_HOURS = 24   // the longest the server can keep the data (services/retention.py)

function usePrivacyFacts(): PrivacyFacts | null {
  const [facts, setFacts] = useState<PrivacyFacts | null>(null)
  useEffect(() => {
    let cancelled = false
    getPrivacy().then((next) => !cancelled && setFacts(next)).catch(() => {})
    return () => {
      cancelled = true
    }
  }, [])
  return facts
}

export function PrivacyNote() {
  const { t } = useT()
  const facts = usePrivacyFacts()
  const service = facts?.text_provider ?? null
  const name = service?.name ?? t.privacy.anyService
  const hours = t.privacy.hours(facts?.retention_hours ?? PROMISED_HOURS)
  return (
    <section className="privacy" aria-labelledby="privacy-title">
      <h3 id="privacy-title" className="privacy__title">{t.privacy.title}</h3>
      <p>{t.privacy.kept(hours)}</p>
      <p>
        {t.privacy.sent(name)}
        {service && (
          <>
            {' '}
            <a href={service.policy_url} target="_blank" rel="noopener noreferrer">{t.privacy.policy(service.name)}</a>
          </>
        )}
      </p>
      <p className="privacy__advice">{t.privacy.advice}</p>
      <details>
        <summary>{t.privacy.more}</summary>
        <ul>
          {t.privacy.points(hours, name, facts?.voice_provider.name ?? t.privacy.anyService).map((point) => (
            <li key={point}>{point}</li>
          ))}
        </ul>
      </details>
    </section>
  )
}

export function ExpiredNotice() {
  const { t } = useT()
  const facts = usePrivacyFacts()
  return (
    <div className="notice">   {/* announced by the live region of App.tsx */}
      <p className="notice__title">{t.privacy.expiredTitle}</p>
      <p>{t.privacy.expired(t.privacy.hours(facts?.retention_hours ?? PROMISED_HOURS))}</p>
    </div>
  )
}
