// BEN-01: optional company input under the upload card: SIREN / SIRET with its lookup, and a NAF code.
// Minimal interface: the company card in the report is not part of BEN-01 (DECISIONS.md, D31).
// The lookup shows codes and INSEE labels only; a code that is not in NAF rev. 2 is shown, never put in the
// NAF field: Naf2025.tsx says what it becomes (BEN-06). Server messages are French: they get lang="fr".

import { useId, useRef, useState } from 'react'
import { ApiError, lookupCompany } from '../api'
import { naf2025Code, shownNaf } from '../naf2025.ts'
import { Naf2025 } from './Naf2025'
import { nafToPrefill, normalizeCompanyId, type CompanyProfile } from '../company'
import { useT } from '../i18n/useT'
import { NafActivity } from './NafActivity'

interface Props {
  siren: string
  naf: string   // BEN-06: « 47.24Y>47.81Z » when the user picked an activity; the field shows the second code
  disabled: boolean
  onSiren: (value: string) => void
  onNaf: (value: string) => void
}

function frenchDate(iso: string): string {
  const [year, month, day] = iso.split('-')
  return `${day}/${month}/${year}`
}

export function CompanyFields({ siren, naf: kept, disabled, onSiren, onNaf }: Props) {
  const { t } = useT()
  const id = useId()
  const naf = shownNaf(kept)
  const nafField = useRef<HTMLInputElement>(null)
  const lookups = useRef(0)   // an answer about a number that was changed meanwhile is not used
  const [profile, setProfile] = useState<CompanyProfile | null>(null)
  const [message, setMessage] = useState<{ text: string; fromServer: boolean } | null>(null)
  const [searching, setSearching] = useState(false)

  async function search() {
    setProfile(null)
    const identifier = normalizeCompanyId(siren)
    if (!identifier) {
      setMessage({ text: t.company.invalidId, fromServer: false })
      return
    }
    setSearching(true)
    setMessage(null)
    const current = ++lookups.current
    try {
      const { company } = await lookupCompany(identifier)
      if (current !== lookups.current) return
      setProfile(company)
      const code = nafToPrefill(company)
      if (code && !nafField.current?.value.trim()) onNaf(code)
    } catch (error) {
      if (current !== lookups.current) return
      if (error instanceof ApiError && error.code !== 'api_down') {
        setMessage({ text: error.message, fromServer: true })
      } else {
        setMessage({ text: t.errors.apiDown, fromServer: false })
      }
    } finally {
      if (current === lookups.current) setSearching(false)
    }
  }

  // Another number: what was read for the former one goes away, the code that it gave too
  function changeSiren(value: string) {
    onSiren(value)
    if (profile?.code_naf && [kept, naf2025Code(kept)].includes(profile.code_naf)) onNaf('')
    setProfile(null)
    setMessage(null)
    lookups.current += 1
    setSearching(false)
  }

  const unknown = t.company.unknown
  return (
    <fieldset className="company">
      <legend className="company__legend">{t.company.legend}</legend>
      <p className="company__hint">{t.company.hint}</p>
      <div className="company__row">
        <div className="company__field">
          <label htmlFor={`${id}-siren`}>{t.company.sirenLabel}</label>
          <input id={`${id}-siren`} type="text" inputMode="numeric" autoComplete="off" spellCheck={false}
            value={siren} disabled={disabled}
            onChange={(event) => changeSiren(event.target.value)} />
        </div>
        <button type="button" className="company__search" disabled={disabled || searching || !siren.trim()}
          onClick={search}>
          {searching ? t.company.searching : t.company.search}
        </button>
      </div>
      <div role="status" aria-live="polite">
        {message && <p className="company__message" lang={message.fromServer ? 'fr' : undefined}>{message.text}</p>}
        {profile && (
          <dl className="company__profile">
            <dt>{t.company.naf}</dt>
            <dd>
              {profile.code_naf ?? unknown} ({profile.nomenclature})
              {profile.conversion && <> : <span lang="fr">{profile.conversion.label}</span></>}
              {profile.code_naf && !profile.naf_transmis && !profile.conversion && <> : {t.company.notTransmitted}</>}
            </dd>
            <dt>{t.company.legalForm}</dt>
            <dd lang="fr">{profile.forme_juridique.libelle ?? profile.forme_juridique.code ?? unknown}</dd>
            <dt>{t.company.headcount}</dt>
            <dd lang="fr">
              {profile.effectif.libelle ?? profile.effectif.code ?? unknown}
              {profile.effectif.annee && ` (${profile.effectif.annee})`}
            </dd>
            <dt>{t.company.region}</dt>
            <dd lang="fr">{profile.region.libelle ?? profile.region.code ?? unknown}</dd>
            {!profile.active && <dd className="company__ceased">{t.company.ceased}</dd>}
            <dd className="company__source">{t.company.source(frenchDate(profile.consulte_le))}</dd>
          </dl>
        )}
      </div>
      <div className="company__field">
        <label htmlFor={`${id}-naf`}>{t.company.nafLabel}</label>
        <input id={`${id}-naf`} ref={nafField} type="text" autoComplete="off" spellCheck={false} placeholder="00.00A"
          value={naf} disabled={disabled} onChange={(event) => onNaf(event.target.value)} />
        <NafActivity naf={naf} />
      </div>
      <Naf2025 naf={kept} read={profile?.conversion ?? null} disabled={disabled} onNaf={onNaf} />
    </fieldset>
  )
}
