import { SIGN_LABEL } from '../labels'
import { Sign } from './Sign'

const LEGEND = [
  { type: 'bon', text: 'ce qui va bien' },
  { type: 'mauvais', text: 'ce qui va mal' },
  { type: 'action', text: 'ce qu’il faut faire' },
] as const

export function Empty({ busy, onExample }: { busy: boolean; onExample: () => void }) {
  return (
    <section className="empty" aria-labelledby="empty-title">
      <h2 id="empty-title" className="page-title">Analyse du bilan d’une entreprise</h2>
      <p className="lead">
        Déposez le bilan dans le dossier à gauche. Chaque constat est affiché avec sa source, et avec son
        chiffre et sa formule quand l’agent les fournit. L’export du rapport attend votre validation.
      </p>
      <ul className="legend" aria-label="Lecture des constats">
        {LEGEND.map((item) => (
          <li key={item.type}>
            <Sign type={item.type} />
            <span>
              <strong>{SIGN_LABEL[item.type]}</strong> : {item.text}
            </span>
          </li>
        ))}
      </ul>
      <p className="empty__try">
        Pas de PDF sous la main ?{' '}
        <button type="button" className="button" disabled={busy} onClick={onExample}>
          Essayer avec l’exemple fictif
        </button>
      </p>
    </section>
  )
}
