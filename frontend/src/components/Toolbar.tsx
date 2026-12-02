import { SAVED_FILE_URL } from '../api'
import { DropZone } from './DropZone'

interface Props {
  file: File | null
  locked: boolean
  // Off on the welcome screen: the large drop zone of the page takes the PDF there
  showPdf: boolean
  // Off on the welcome screen too: the page offers the example under the drop zone
  showExample: boolean
  canSave: boolean
  onFile: (file: File) => void
  onRefuse: (message: string) => void
  onLaunch: () => void
  onExample: () => void
  onPickSaved: () => void
}

// The file actions, in the band. Same locks as before: nothing starts while an analysis,
// a loading, a decision or a chat question runs.
export function Toolbar(props: Props) {
  const { file, locked, showPdf, showExample, canSave } = props
  return (
    <nav className="toolbar" aria-label="Dossier">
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
      {showExample && (
        <button type="button" className="tool" disabled={locked} onClick={props.onExample}
          title="Essayer avec l’exemple fictif : sans quota ni réseau, aucun appel au modèle">
          Exemple fictif
        </button>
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
