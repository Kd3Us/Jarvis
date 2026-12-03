import { inReadingOrder, plural, sectionId } from '../format'
import { useT } from '../i18n/useT'
import { sectionTitle } from '../labels'
import type { Finding, FindingGroup } from '../types'
import { Sign } from './Sign'

function FictiveBadge() {
  const { t } = useT()
  return (
    <span className="badge-fictive" title={t.findings.fictiveTitle}>
      {t.findings.fictive}
      <span className="visually-hidden">{t.findings.fictiveHidden}</span>
    </span>
  )
}

// The text, figure, source, formula and agent come from the backend, in French: lang="fr"
function FindingItem({ finding }: { finding: Finding }) {
  const { t } = useT()
  return (
    <li className="finding">
      <div className="finding__figure">
        {finding.chiffre ? (
          <p className="figure">
            <span className="visually-hidden">{t.findings.figure}</span>
            <span lang="fr">{finding.chiffre}</span>
          </p>
        ) : (
          <p className="figure figure--none">{t.findings.noFigure}</p>
        )}
      </div>
      <div className="finding__body">
        <p className="finding__text" lang="fr">{finding.texte}</p>
        <dl className="finding__meta">
          <div>
            <dt>{t.findings.source}</dt>
            <dd>
              {finding.fictive && <FictiveBadge />}
              <span className="finding__source" lang="fr">{finding.source_affichee}</span>
            </dd>
          </div>
          {finding.formule && (
            <div>
              <dt>{t.findings.formula}</dt>
              <dd className="finding__formula" lang="fr">{finding.formule}</dd>
            </div>
          )}
          <div>
            <dt>{t.findings.agent}</dt>
            <dd lang="fr">{finding.agent}</dd>
          </div>
        </dl>
      </div>
    </li>
  )
}

export function Findings({ groups }: { groups: FindingGroup[] }) {
  const { t } = useT()
  return (
    <>
      {inReadingOrder(groups).map((group) => {
        const count = group.findings.length
        return (
          <section key={group.type} id={sectionId(group.type)} className={`section section--${group.type}`}
            aria-labelledby={`${sectionId(group.type)}-title`} tabIndex={-1}>
            <header className="section__head">
              <Sign type={group.type} />
              <h2 id={`${sectionId(group.type)}-title`}>{sectionTitle(t, group.type)}</h2>
              <span className="section__count">
                {group.type === 'action'
                  ? plural(t, count, t.findings.action, t.findings.actions)
                  : plural(t, count, t.findings.finding, t.findings.findings)}
              </span>
            </header>
            {count === 0 ? (
              <p className="section__empty">{t.findings.none}</p>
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
