// « Limites », written by the code (D20: backend/agents/limits.py), under the tabs and outside
// them: visible whatever the tab. No limit: nothing, as the backend writes no section then.

import { useT } from '../i18n/useT'
import { GlossaryText } from './Glossary'

export function Limits({ limits }: { limits: string[] }) {
  const { t } = useT()
  if (limits.length === 0) return null
  return (
    <section className="limits" aria-labelledby="limits-title">
      <h2 id="limits-title" className="section-title">{t.report.limitsTitle}</h2>
      <p className="muted small">{t.report.limitsNote}</p>
      {/* Fixed sentences of the backend, in French */}
      <ul className="limits__list" lang="fr">
        {limits.map((limit, i) => (
          <li key={i}><GlossaryText text={limit} /></li>
        ))}
      </ul>
    </section>
  )
}
