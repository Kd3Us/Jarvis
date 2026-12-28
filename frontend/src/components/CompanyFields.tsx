// BEN-01: optional company input under the upload card: SIREN / SIRET with its lookup, and a NAF code.
// Minimal interface: the company card in the report is not part of BEN-01 (DECISIONS.md, D31).
// The lookup shows codes and INSEE labels only; a code not guaranteed in NAF rev. 2 is shown,
// never put in the NAF field. Server messages are French: they get lang="fr".

import { useId, useState } from 'react'
import { ApiError, lookupCompany } from '../api'
import { nafToPrefill, normalizeCompanyId, type CompanyProfile } from '../company'
import { useT } from '../i18n/useT'
import { NafActivity } from './NafActivity'

interface Props {
  siren: string
  naf: string
  disabled: boolean
  onSiren: (value: string) => void
  onNaf: (value: string) => void
}

function frenchDate(iso: string): string {
  const [year, month, day] = iso.split('-')
  return `${day}/${month}/${year}`
}

export function CompanyFields({ siren, naf, disabled, onSiren, onNaf }: Props) {
  const { t } = useT()
  const id = useId()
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
    try {
      const { company } = await lookupCompany(identifier)
      setProfile(company)
      const code = nafToPrefill(company)
      if (code && !naf.trim()) onNaf(code)
    } catch (error) {
      if (error instanceof ApiError && error.code !== 'api_down') {
        setMessage({ text: error.message, fromServer: true })
      } else {
        setMessage({ text: t.errors.apiDown, fromServer: false })
      }
    } finally {
      setSearching(false)
    }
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
            onChange={(event) => {
              onSiren(event.target.value)
              setProfile(null)
              setMessage(null)
            }} />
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
              {profile.code_naf && !profile.naf_transmis && <> : {t.company.notTransmitted}</>}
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
        <input id={`${id}-naf`} type="text" autoComplete="off" spellCheck={false} placeholder="00.00A"
          value={naf} disabled={disabled} onChange={(event) => onNaf(event.target.value)} />
        <NafActivity naf={naf} />
      </div>
    </fieldset>
  )
}
