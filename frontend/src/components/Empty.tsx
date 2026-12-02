import { SIGN_LABEL } from '../labels'
import { DropZone } from './DropZone'
import { Sign } from './Sign'

const LEGEND = [
  { type: 'mauvais', text: 'ce qui va mal' },
  { type: 'bon', text: 'ce qui va bien' },
  { type: 'action', text: 'ce qu’il faut faire' },
] as const

export function EmptyHero() {
  return (
    <div className="hero">
      <h1 className="hero__title">Analyse du bilan d’une entreprise</h1>
      <p className="hero__lead">
        Chaque constat est affiché avec sa source, et avec son chiffre et sa formule quand l’agent les fournit.
        L’export du rapport attend votre validation.
      </p>
    </div>
  )
}

interface Props {
  file: File | null
  busy: boolean
  onFile: (file: File) => void
  onRefuse: (message: string) => void
  onLaunch: () => void
  onExample: () => void
}

export function Empty({ file, busy, onFile, onRefuse, onLaunch, onExample }: Props) {
  return (
    <section className="welcome" aria-labelledby="welcome-title">
      <h2 id="welcome-title" className="visually-hidden">Déposer le bilan</h2>
      <div className="welcome__start">
        <DropZone variant="large" file={file} disabled={busy} onFile={onFile} onRefuse={onRefuse} />
        <button type="button" className="button button--primary welcome__launch" disabled={!file || busy}
          onClick={onLaunch}>
          Lancer l’analyse
        </button>
      </div>
      <p className="welcome__try">
        Pas de PDF sous la main ?{' '}
        <button type="button" className="button" disabled={busy} onClick={onExample}>
          Essayer avec l’exemple fictif
        </button>
        <span className="muted small">Sans quota ni réseau : aucun appel au modèle.</span>
      </p>
      <ul className="legend" aria-label="Lecture des constats">
        {LEGEND.map((item) => (
          <li key={item.type} className={`legend__item legend__item--${item.type}`}>
            <Sign type={item.type} />
            <span>
              <strong>{SIGN_LABEL[item.type]}</strong> : {item.text}
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}
