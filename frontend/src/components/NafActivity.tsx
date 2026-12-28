// BEN-02: under the « Code NAF » field, what the code means and which activities are close to it, with the reason of each
// one. Nothing when the code is not complete or when the API does not answer: the field works without it. Nothing for a code of
// the NAF 2025 either (its last letter says so, no code of the NAF rév. 2 has it): BEN-06 converts it.

import { useEffect, useId, useState } from 'react'
import { ApiError } from '../api'
import { cleanNafCode } from '../company'
import { useT } from '../i18n/useT'
import { describeNaf } from '../naf'
import type { NafProfile } from '../naf'
import '../styles/naf.css'

export function NafActivity({ naf }: { naf: string }) {
  const typed = cleanNafCode(naf)
  const code = typed && !/[GHJKLY]$/.test(typed) ? typed : null
  const [found, setFound] = useState<{ code: string; profile: NafProfile | null; problem: string } | null>(null)

  useEffect(() => {
    if (!code) return
    let outdated = false
    describeNaf(code).then((profile) => {
      if (!outdated) setFound({ code, profile, problem: '' })
    }).catch((error: unknown) => {
      // Only a wrong code is said: another failure (API stopped, labels missing) says nothing about what was typed
      const wrong = error instanceof ApiError && ['invalid_naf', 'naf_not_found'].includes(error.code)
      if (!outdated) setFound({ code, profile: null, problem: wrong ? error.message : '' })
    })
    return () => {
      outdated = true
    }
  }, [code])

  const current = found?.code === code ? found : null   // never the label of the previous code
  return (
    <>
      <div role="status">
        {current?.problem && <p className="company__message" lang="fr">{current.problem}</p>}
        {current?.profile && <p className="company__activity" lang="fr">{current.profile.label}</p>}
      </div>
      {current?.profile && <Close profile={current.profile} />}
    </>
  )
}

function Close({ profile }: { profile: NafProfile }) {
  const { t } = useT()
  const id = useId()
  if (profile.close.length === 0) return <p className="company__hint">{t.company.noClose}</p>
  return (
    <details className="close-activities">
      <summary id={id}>{t.company.close(profile.close.length)}</summary>
      <ul aria-labelledby={id} lang="fr">
        {profile.close.map(({ code, label, reason }) => (
          <li key={code}>
            <b>{code}</b> — {label}{' '}
            <span className="close-activities__reason">{reason}</span>
          </li>
        ))}
      </ul>
      <p className="company__hint">{t.company.compared(profile.compared_class)}</p>
    </details>
  )
}
