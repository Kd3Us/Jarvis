import { useRef, useState, type DragEvent } from 'react'

interface Props {
  file: File | null
  disabled: boolean
  onFile: (file: File) => void
  onRefuse: (message: string) => void
}

function size(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} Ko`
  return `${(bytes / (1024 * 1024)).toFixed(1).replace('.', ',')} Mo`
}

// One PDF only. The limits (5 Mo, 20 pages) and the readable reasons are checked by the server.
export function DropZone({ file, disabled, onFile, onRefuse }: Props) {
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

  function onDrop(event: DragEvent) {
    event.preventDefault()
    setOver(false)
    if (!disabled) take(event.dataTransfer.files)
  }

  return (
    <div
      className={`drop${over ? ' is-over' : ''}${file ? ' has-file' : ''}`}
      onDragOver={(event) => {
        event.preventDefault()
        if (!disabled) setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
    >
      <input
        ref={input}
        id="pdf-input"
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
      {file ? (
        <p className="drop__file">
          <span className="drop__name">{file.name}</span>
          <span className="drop__size">{size(file.size)}, gardé en mémoire, jamais enregistré</span>
        </p>
      ) : (
        <p className="drop__hint">
          Glissez le bilan ici
          <span className="drop__limits">Un PDF, 5 Mo et 20 pages au plus</span>
        </p>
      )}
      <button type="button" className="button button--quiet" disabled={disabled}
        onClick={() => input.current?.click()}>
        {file ? 'Choisir un autre PDF' : 'Choisir un PDF'}
      </button>
    </div>
  )
}
