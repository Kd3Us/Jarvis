import { SIGN_LABEL } from '../labels'
import { DropZone } from './DropZone'
import { Sign } from './Sign'

const LEGEND = [
  { type: 'mauvais', text: 'Ce qui va mal' },
  { type: 'bon', text: 'Ce qui va bien' },
  { type: 'action', text: 'Ce qu’il faut faire' },
] as const

function ArrowIcon() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true" focusable="false">
      <path d="M5 12h13M13.5 7.5 18 12l-4.5 4.5" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round"
        strokeWidth="1.7" />
    </svg>
  )
}

export function EmptyHero() {
  return (
    <div className="hero hero--welcome">
      {/* 1. Titre et texte d'introduction */}
      <div>
        <p className="kicker">
          <span className="kicker__dot" aria-hidden="true" />
          Dossier d’analyse · 01
        </p>
        <h1 className="hero__title hero__title--big">
          Votre bilan parle.
          <span className="hero__accent">Jarvis vous l’explique.</span>
        </h1>
        <p className="hero__lead">
          Chaque constat est accompagné de sa source, et de son chiffre et sa formule quand ils existent.
          Vous gardez la main avant l’export du rapport.
        </p>
      </div>

      {/* 2. Encadré « La méthode Jarvis » (écran large seulement) */}
      <aside className="method hero__aside">
        <p className="method__label">La méthode Jarvis</p>
        <p className="method__quote">« Pas de conclusion sans preuve. »</p>
        <ul className="method__list">
          <li>Source identifiée</li>
          <li>Calcul explicité</li>
          <li>Décision validée</li>
        </ul>
      </aside>
    </div>
  )
}

interface Props {
  file: File | null
  busy: boolean
  onFile: (file: File) => void
  onRefuse: (message: string) => void
  onLaunch: () => void
}

export function Empty({ file, busy, onFile, onRefuse, onLaunch }: Props) {
  return (
    <section className="welcome" aria-labelledby="welcome-title">
      <h2 id="welcome-title" className="visually-hidden">Déposer le bilan</h2>

      {/* 1. La carte de dépôt */}
      <div className="sheet">
        <div className="sheet__head">
          <p className="sheet__step">
            <span className="sheet__num">ÉTAPE 01</span>
            <span className="sheet__name">Document source</span>
          </p>
          <p className="sheet__tag">PDF / confidentiel</p>
        </div>
        <DropZone variant="large" file={file} disabled={busy} onFile={onFile} onRefuse={onRefuse} />
        <button type="button" className="sheet__launch" disabled={!file || busy} onClick={onLaunch}>
          Lancer l’analyse
          <ArrowIcon />
        </button>
      </div>

      {/* 2. La légende : les trois types de constats */}
      <div className="grammar">
        <p className="grammar__title">La grammaire Jarvis</p>
        <ul className="legend" aria-label="Lecture des constats">
          {LEGEND.map((item) => (
            <li key={item.type} className="legend__item">
              <Sign type={item.type} />
              <span>
                <strong className="legend__name">{SIGN_LABEL[item.type]}</strong>
                <span className="legend__text">{item.text}</span>
              </span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
