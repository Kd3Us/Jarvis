import { useRef, useState, type DragEvent, type MouseEvent } from 'react'

interface Props {
  file: File | null
  disabled: boolean
  onFile: (file: File) => void
  onRefuse: (message: string) => void
  // « large »: the welcome screen. « compact »: the toolbar of the band, once there are results.
  variant: 'large' | 'compact'
}

function size(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} Ko`
  return `${(bytes / (1024 * 1024)).toFixed(1).replace('.', ',')} Mo`
}

function UploadIcon() {
  return (
    <svg width="27" height="27" viewBox="0 0 24 24" fill="none" aria-hidden="true" focusable="false">
      <path d="M12 15.5V5.5M8.25 9.25 12 5.5l3.75 3.75" stroke="currentColor" strokeLinecap="round"
        strokeLinejoin="round" strokeWidth="1.7" />
      <path d="M5 14.5v3.75h14V14.5" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round"
        strokeWidth="1.7" />
    </svg>
  )
}

function FileIcon({ big = false }: { big?: boolean }) {
  const px = big ? 27 : 17
  return (
    <svg width={px} height={px} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
      <path d="M14 3v5h5M12 18v-6M9.5 14.5 12 12l2.5 2.5" />
    </svg>
  )
}

// One PDF only. The limits (5 Mo, 20 pages) and the readable reasons are checked by the server.
export function DropZone({ file, disabled, onFile, onRefuse, variant }: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)

  function take(files: FileList | null) {
    if (!files || files.length === 0) return
    if (files.length > 1) {
      onRefuse('Déposez un seul fichier PDF à la fois.')
      return
    }
    onFile(files[0])
  }

  const dropHandlers = {
    onDragOver: (event: DragEvent) => {
      event.preventDefault()
      if (!disabled) setOver(true)
    },
    onDragLeave: () => setOver(false),
    onDrop: (event: DragEvent) => {
      event.preventDefault()
      setOver(false)
      if (!disabled) take(event.dataTransfer.files)
    },
  }

  const picker = (
    <input
      ref={input}
      type="file"
      accept="application/pdf,.pdf"
      className="visually-hidden"
      tabIndex={-1}
      disabled={disabled}
      onChange={(event) => {
        take(event.target.files)
        event.target.value = ''
      }}
    />
  )

  if (variant === 'compact') {
    return (
      <div className={`drop-compact${over ? ' is-over' : ''}`} {...dropHandlers}>
        {picker}
        {file && (
          <p className="drop-compact__file" title={file.name}>
            <span className="visually-hidden">PDF choisi : </span>
            <span className="drop-compact__name">{file.name}</span>
            <span className="drop-compact__size">{size(file.size)}</span>
          </p>
        )}
        <button type="button" className="tool tool--dashed" disabled={disabled}
          title="Un PDF, 5 Mo et 20 pages au plus. Vous pouvez aussi le glisser ici."
          onClick={() => input.current?.click()}>
          <FileIcon />
          {file ? 'Changer de PDF' : 'Déposer un PDF'}
        </button>
      </div>
    )
  }

  // Le bouton est dans la zone cliquable : on arrête le clic ici pour ne pas ouvrir la fenêtre deux fois
  function openFromButton(event: MouseEvent) {
    event.stopPropagation()
    input.current?.click()
  }

  return (
    <>
      {/* 1. Le champ fichier reste hors de la zone, pour que son clic ne remonte pas jusqu'à elle */}
      {picker}

      {/* 2. Toute la zone est cliquable à la souris ; au clavier, on passe par le bouton */}
      <div className={`drop${over ? ' is-over' : ''}${file ? ' has-file' : ''}${disabled ? ' is-disabled' : ''}`}
        {...dropHandlers}
        onClick={() => {
          if (!disabled) input.current?.click()
        }}>
        <span className="drop__icon">{file ? <FileIcon big /> : <UploadIcon />}</span>
        {file ? (
          <>
            <p className="drop__name">{file.name}</p>
            <p className="drop__hint">{size(file.size)} · Prêt à être analysé</p>
            <button type="button" className="drop__browse drop__browse--replace" disabled={disabled}
              onClick={openFromButton}>
              Remplacer le fichier
            </button>
          </>
        ) : (
          <>
            <p className="drop__name">Glissez le PDF de votre bilan ici</p>
            <p className="drop__hint">
              ou{' '}
              <button type="button" className="drop__browse" disabled={disabled} onClick={openFromButton}>
                parcourez vos fichiers
              </button>
            </p>
            <p className="drop__limits">
              <span>PDF uniquement</span>
              <span>5 Mo max.</span>
              <span>20 pages max.</span>
            </p>
          </>
        )}
      </div>
    </>
  )
}
