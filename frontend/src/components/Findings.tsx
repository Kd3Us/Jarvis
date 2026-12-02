import { inReadingOrder, plural, sectionId } from '../format'
import { SECTION_TITLE } from '../labels'
import type { Finding, FindingGroup } from '../types'
import { Sign } from './Sign'

function FictiveBadge() {
  return (
    <span className="badge-fictive" title="Données fictives : démonstration, pas l'entreprise analysée">
      Fictif
      <span className="visually-hidden"> : données de démonstration, pas l'entreprise analysée</span>
    </span>
  )
}

function FindingItem({ finding }: { finding: Finding }) {
  return (
    <li className="finding">
      <div className="finding__figure">
        {finding.chiffre ? (
          <p className="figure">
            <span className="visually-hidden">Chiffre : </span>
            {finding.chiffre}
          </p>
        ) : (
          <p className="figure figure--none">Sans chiffre</p>
        )}
      </div>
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
          {finding.formule && (
            <div>
              <dt>Formule</dt>
              <dd className="finding__formula">{finding.formule}</dd>
            </div>
          )}
          <div>
            <dt>Agent</dt>
            <dd>{finding.agent}</dd>
          </div>
        </dl>
      </div>
    </li>
  )
}

export function Findings({ groups }: { groups: FindingGroup[] }) {
  return (
    <>
      {inReadingOrder(groups).map((group) => {
        const count = group.findings.length
        return (
          <section key={group.type} id={sectionId(group.type)} className={`section section--${group.type}`}
            aria-labelledby={`${sectionId(group.type)}-title`} tabIndex={-1}>
            <header className="section__head">
              <Sign type={group.type} />
              <h2 id={`${sectionId(group.type)}-title`}>{SECTION_TITLE[group.type]}</h2>
              <span className="section__count">
                {group.type === 'action' ? plural(count, 'action', 'actions') : plural(count, 'constat', 'constats')}
              </span>
            </header>
            {count === 0 ? (
              <p className="section__empty">Aucun constat.</p>
            ) : (
              <ul className="findings">
                {group.findings.map((finding, i) => (
                  <FindingItem key={i} finding={finding} />
                ))}
              </ul>
            )}
          </section>
        )
      })}
    </>
  )
}
