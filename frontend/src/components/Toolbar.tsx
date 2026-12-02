import { SAVED_FILE_URL } from '../api'
import { DropZone } from './DropZone'

function HomeIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" aria-hidden="true" focusable="false">
      <path d="M4.5 11 12 4.5l7.5 6.5M6.5 9.5v9.5h11V9.5" stroke="currentColor" strokeWidth="1.7"
        strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

interface Props {
  file: File | null
  locked: boolean
  // Off on the welcome screen: the large drop zone of the page takes the PDF there
  showPdf: boolean
  canSave: boolean
  // On after an analysis (finished or stopped): back to the welcome screen
  showHome: boolean
  onFile: (file: File) => void
  onRefuse: (message: string) => void
  onLaunch: () => void
  onPickSaved: () => void
  onHome: () => void
}

// The file actions, in the band. Same locks as before: nothing starts while an analysis,
// a loading, a decision or a chat question runs.
export function Toolbar(props: Props) {
  const { file, locked, showPdf, canSave, showHome } = props
  return (
    <nav className="toolbar" aria-label="Dossier">
      {/* 1. Retour à l'accueil, après une analyse réussie ou arrêtée */}
      {showHome && (
        <>
          <button type="button" className="tool" disabled={locked} onClick={props.onHome}>
            <HomeIcon />
            Nouveau bilan
          </button>
          <span className="toolbar__sep" aria-hidden="true" />
        </>
      )}
      {showPdf && (
        <>
          <DropZone variant="compact" file={file} disabled={locked} onFile={props.onFile}
            onRefuse={props.onRefuse} />
          <button type="button" className="tool tool--solid" disabled={!file || locked} onClick={props.onLaunch}>
            Lancer l’analyse
          </button>
          <span className="toolbar__sep" aria-hidden="true" />
        </>
      )}
      <button type="button" className="tool" disabled={locked} onClick={props.onPickSaved}
        title="Charger une analyse enregistrée (fichier JSON) : sans quota ni réseau, aucun appel au modèle">
        Charger une analyse
      </button>
      {canSave && (
        <a className="tool" href={SAVED_FILE_URL} download title="Enregistrer cette analyse (fichier JSON)">
          Enregistrer l’analyse
        </a>
      )}
    </nav>
  )
}
