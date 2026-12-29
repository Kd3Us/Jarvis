// BEN-06: under « Code NAF », what a code of the NAF 2025 is in the NAF rév. 2 of the sector ratios. Two sources: the code
// typed in the field, or, when the field is empty, the one that the directory gave for the SIREN. With several activities
// the user picks his own, which fills the field. Without the API nothing is shown: the server converts the code anyway.

import { useEffect, useId, useState } from 'react'
import { ApiError, call } from '../api'
import { useT } from '../i18n/useT'
import { naf2025Code, pick, pickedCode, type NafConversion } from '../naf2025.ts'
import '../styles/naf-2025.css'

interface Props {
  naf: string                  // whole: « 47.24Y », then « 47.24Y>47.81Z »
  read: NafConversion | null   // from the directory
  disabled: boolean
  onNaf: (value: string) => void
}

export function Naf2025({ naf, read, disabled, onNaf }: Props) {
  const { t } = useT()
  const id = useId()
  const code = naf2025Code(naf)
  const [typed, setTyped] = useState<NafConversion | null>(null)
  const [refused, setRefused] = useState<{ code: string; message: string } | null>(null)
  const toAsk = code === read?.code ? null : code

  useEffect(() => {
    if (!toAsk) return
    let outdated = false
    call<NafConversion>(`/api/naf-2025?${new URLSearchParams({ code: toAsk })}`).then((found) => {
      if (!outdated) setTyped(found)
    }).catch((error: unknown) => {
      if (!outdated && error instanceof ApiError && error.code === 'naf_not_found') setRefused({ code: toAsk, message: error.message })
    })
    return () => {
      outdated = true
    }
  }, [toAsk])

  // What the analysis will use: the field, else the code of the directory
  const conversion = naf.trim() ? [read, typed].find((known) => code && known?.code === code) : read
  const several = conversion && !conversion.compared_class && conversion.equivalents.length > 0
  return (
    <div className="naf-2025">
      <div role="status">
        {conversion && <p className="company__hint">{sentence(conversion, t.company)}</p>}
        {!conversion && code && refused?.code === code && <p className="company__message" lang="fr">{refused.message}</p>}
      </div>
      {several && (
        <fieldset className="naf-2025__choices" disabled={disabled}>
          <legend>{t.company.yourActivity}</legend>
          <div className="naf-2025__list" lang="fr">
            {conversion.equivalents.map((activity) => (
              <label key={activity.code}>
                <input type="radio" name={id} checked={pickedCode(naf) === activity.code}
                  onChange={() => onNaf(pick(conversion.code, activity.code))} />
                <span><b>{activity.code}</b> {activity.label}</span>
              </label>
            ))}
          </div>
          {!pickedCode(naf) && <p className="company__hint">{t.company.noChoice}</p>}
        </fieldset>
      )}
    </div>
  )
}

function sentence({ code, equivalents, compared_class: compared }: NafConversion, words: ReturnType<typeof useT>['t']['company']): string {
  if (compared) return words.converted(code, compared)
  return equivalents.length > 0 ? words.several(code, equivalents.length) : words.noEquivalent(code)
}
