import { useRef, useState, type DragEvent } from 'react'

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

function FileIcon({ big = false }: { big?: boolean }) {
  const px = big ? 30 : 17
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

  return (
    <div className={`drop${over ? ' is-over' : ''}${file ? ' has-file' : ''}`} {...dropHandlers}>
      {picker}
      <span className="drop__icon"><FileIcon big /></span>
      {file ? (
        <p className="drop__text">
          <span className="drop__name">{file.name}</span>
          <span className="drop__hint">{size(file.size)}, gardé en mémoire, jamais enregistré</span>
        </p>
      ) : (
        <p className="drop__text">
          <span className="drop__name">Glissez le PDF du bilan ici</span>
          <span className="drop__hint">Un PDF, 5 Mo et 20 pages au plus</span>
        </p>
      )}
      <button type="button" className="button" disabled={disabled} onClick={() => input.current?.click()}>
        {file ? 'Choisir un autre PDF' : 'Choisir un PDF'}
      </button>
    </div>
  )
}
