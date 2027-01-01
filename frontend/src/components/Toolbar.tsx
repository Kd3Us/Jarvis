import { useT } from '../i18n/useT'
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
  saveLocked: boolean
  // On after an analysis (finished or stopped): back to the welcome screen
  showHome: boolean
  onFile: (file: File) => void
  onRefuse: (message: string) => void
  onLaunch: () => void
  onPickSaved: () => void
  onSave: () => void
  onHome: () => void
}

// The file actions, in the band. Same locks as before: nothing starts while an analysis,
// a loading, a decision or a chat question runs.
export function Toolbar(props: Props) {
  const { file, locked, showPdf, canSave, showHome } = props
  const { t } = useT()
  return (
    <nav className="toolbar" aria-label={t.toolbar.label}>
      {/* 1. Back to the welcome screen, after a successful or stopped analysis */}
      {showHome && (
        <>
          <button type="button" className="tool" disabled={locked} onClick={props.onHome}>
            <HomeIcon />
            {t.toolbar.home}
          </button>
          <span className="toolbar__sep" aria-hidden="true" />
        </>
      )}
      {showPdf && (
        <>
          <DropZone variant="compact" file={file} disabled={locked} onFile={props.onFile}
            onRefuse={props.onRefuse} />
          <button type="button" className="tool tool--solid" disabled={!file || locked} onClick={props.onLaunch}>
            {t.common.launch}
          </button>
          <span className="toolbar__sep" aria-hidden="true" />
        </>
      )}
      <button type="button" className="tool" disabled={locked} onClick={props.onPickSaved}
        title={t.toolbar.loadTitle}>
        {t.toolbar.load}
      </button>
      {canSave && (
        <button type="button" className="tool" disabled={props.saveLocked} onClick={props.onSave} title={t.toolbar.saveTitle}>
          {t.toolbar.save}
        </button>
      )}
    </nav>
  )
}
