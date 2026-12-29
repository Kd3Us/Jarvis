import { useT } from '../i18n/useT'
import { signLabel } from '../labels'
import { CompanyFields } from './CompanyFields'
import { DropZone } from './DropZone'
import { PrivacyNote } from './Privacy'
import { Sign } from './Sign'

const LEGEND = ['mauvais', 'bon', 'action'] as const

function ArrowIcon() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true" focusable="false">
      <path d="M5 12h13M13.5 7.5 18 12l-4.5 4.5" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round"
        strokeWidth="1.7" />
    </svg>
  )
}

export function EmptyHero() {
  const { t } = useT()
  return (
    <div className="hero hero--welcome">
      {/* 1. Title and introduction text */}
      <div>
        <p className="kicker">
          <span className="kicker__dot" aria-hidden="true" />
          {t.empty.kicker}
        </p>
        <h1 className="hero__title hero__title--big">
          {t.empty.title}
          <span className="hero__accent">{t.empty.titleAccent}</span>
        </h1>
        <p className="hero__lead">{t.empty.lead}</p>
      </div>

      {/* 2. « La méthode Echo » box (wide screen only) */}
      <aside className="method hero__aside">
        <p className="method__label">{t.empty.methodLabel}</p>
        <p className="method__quote">{t.empty.methodQuote}</p>
        <ul className="method__list">
          {t.empty.methodList.map((item) => (
            <li key={item}>{item}</li>
          ))}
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
  // BEN-01: optional SIREN / SIRET and NAF code sent with the PDF
  siren: string
  naf: string
  onSiren: (value: string) => void
  onNaf: (value: string) => void
}

export function Empty({ file, busy, onFile, onRefuse, onLaunch, siren, naf, onSiren, onNaf }: Props) {
  const { t } = useT()
  return (
    <section className="welcome" aria-labelledby="welcome-title">
      <h2 id="welcome-title" className="visually-hidden">{t.empty.heading}</h2>

      {/* 1. The upload card */}
      <div className="sheet">
        <div className="sheet__head">
          <p className="sheet__step">
            <span className="sheet__num">{t.empty.step}</span>
            <span className="sheet__name">{t.empty.stepName}</span>
          </p>
          <p className="sheet__tag">PDF</p>
        </div>
        <DropZone variant="large" file={file} disabled={busy} onFile={onFile} onRefuse={onRefuse} />
        <CompanyFields siren={siren} naf={naf} disabled={busy} onSiren={onSiren} onNaf={onNaf} />
        {/* QUA-05: just before the button that sends the document */}
        <PrivacyNote />
        <button type="button" className="sheet__launch" disabled={!file || busy} onClick={onLaunch}>
          {t.common.launch}
          <ArrowIcon />
        </button>
      </div>

      {/* 2. The legend: the three types of findings */}
      <div className="grammar">
        <p className="grammar__title">{t.empty.grammarTitle}</p>
        <ul className="legend" aria-label={t.empty.legendLabel}>
          {LEGEND.map((type) => (
            <li key={type} className="legend__item">
              <Sign type={type} />
              <span>
                <strong className="legend__name">{signLabel(t, type)}</strong>
                <span className="legend__text">{t.empty.legend[type]}</span>
              </span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
