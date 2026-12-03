import { useRef, useState, type DragEvent, type MouseEvent } from 'react'
import type { Dictionary } from '../i18n/dictionary'
import { useT } from '../i18n/useT'

interface Props {
  file: File | null
  disabled: boolean
  onFile: (file: File) => void
  onRefuse: (message: string) => void
  // « large »: the welcome screen. « compact »: the toolbar of the band, once there are results.
  variant: 'large' | 'compact'
}

function size(bytes: number, t: Dictionary): string {
  if (bytes < 1024 * 1024) return t.drop.kilobytes(Math.max(1, Math.round(bytes / 1024)))
  return t.drop.megabytes(bytes / (1024 * 1024))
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

// One PDF only. The limits (5 MB, 20 pages) and the readable reasons are checked by the server.
export function DropZone({ file, disabled, onFile, onRefuse, variant }: Props) {
  const { t } = useT()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)

  function take(files: FileList | null) {
    if (!files || files.length === 0) return
    if (files.length > 1) {
      onRefuse(t.drop.oneFile)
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
            <span className="visually-hidden">{t.drop.chosen}</span>
            <span className="drop-compact__name">{file.name}</span>
            <span className="drop-compact__size">{size(file.size, t)}</span>
          </p>
        )}
        <button type="button" className="tool tool--dashed" disabled={disabled}
          title={t.drop.compactTitle}
          onClick={() => input.current?.click()}>
          <FileIcon />
          {file ? t.drop.change : t.drop.upload}
        </button>
      </div>
    )
  }

  // The button is inside the clickable zone: the click stops here so the dialog does not open twice
  function openFromButton(event: MouseEvent) {
    event.stopPropagation()
    input.current?.click()
  }

  return (
    <>
      {/* 1. The file input stays outside the zone, so that its click does not bubble up to it */}
      {picker}

      {/* 2. The whole zone is clickable with the mouse; with the keyboard, the button is used */}
      <div className={`drop${over ? ' is-over' : ''}${file ? ' has-file' : ''}${disabled ? ' is-disabled' : ''}`}
        {...dropHandlers}
        onClick={() => {
          if (!disabled) input.current?.click()
        }}>
        <span className="drop__icon">{file ? <FileIcon big /> : <UploadIcon />}</span>
        {file ? (
          <>
            <p className="drop__name">{file.name}</p>
            <p className="drop__hint">{size(file.size, t)} · {t.drop.ready}</p>
            <button type="button" className="drop__browse drop__browse--replace" disabled={disabled}
              onClick={openFromButton}>
              {t.drop.replace}
            </button>
          </>
        ) : (
          <>
            <p className="drop__name">{t.drop.dragHere}</p>
            <p className="drop__hint">
              {t.drop.or}{' '}
              <button type="button" className="drop__browse" disabled={disabled} onClick={openFromButton}>
                {t.drop.browse}
              </button>
            </p>
            <p className="drop__limits">
              {t.drop.limits.map((limit) => (
                <span key={limit}>{limit}</span>
              ))}
            </p>
          </>
        )}
      </div>
    </>
  )
}
