import type { Finding, FindingGroup } from '../types'
import { SIGN_LABEL } from '../labels'
import { Sign } from './Sign'

function plural(count: number, word: string): string {
  return `${count} ${word}${count > 1 ? 's' : ''}`
}

function FictiveBadge() {
  return (
    <span className="badge-fictive" title="Données fictives : démonstration, pas l'entreprise analysée">
      Fictif
      <span className="visually-hidden"> : données de démonstration, pas l'entreprise analysée</span>
    </span>
  )
}

function FindingRow({ finding }: { finding: Finding }) {
  return (
    <li className="finding">
      <div className="finding__body">
        <p className="finding__text">{finding.texte}</p>
        <dl className="finding__meta">
          <div>
            <dt>Source</dt>
            <dd>
              {finding.fictive && <FictiveBadge />}
              <span className="finding__source">{finding.source_affichee}</span>
            </dd>
          </div>
          <div>
            <dt>Agent</dt>
            <dd>{finding.agent}</dd>
          </div>
        </dl>
      </div>
      <div className="finding__figure">
        {finding.chiffre ? (
          <p className="figure">
            <span className="visually-hidden">Chiffre : </span>
            {finding.chiffre}
          </p>
        ) : (
          <p className="figure figure--none">
            <span aria-hidden="true">—</span>
            <span className="visually-hidden">Pas de chiffre</span>
          </p>
        )}
        {finding.formule && (
          <p className="formula">
            <span className="visually-hidden">Formule : </span>
            {finding.formule}
          </p>
        )}
      </div>
    </li>
  )
}

export function Findings({ groups }: { groups: FindingGroup[] }) {
  return (
    <div className="ledger">
      {groups.map((group) => (
        <section key={group.type} className={`ledger__group ledger__group--${group.type}`}
          aria-labelledby={`group-${group.type}`}>
          <header className="ledger__head">
            <Sign type={group.type} />
            <h3 id={`group-${group.type}`}>{SIGN_LABEL[group.type]}</h3>
            <span className="ledger__count">{plural(group.findings.length, 'constat')}</span>
          </header>
          {group.findings.length === 0 ? (
            <p className="ledger__empty">Aucun constat.</p>
          ) : (
            <ul className="ledger__rows">
              {group.findings.map((finding, i) => (
                <FindingRow key={i} finding={finding} />
              ))}
            </ul>
          )}
        </section>
      ))}
    </div>
  )
}
