// A question about an image in the chat panel (REV-02): the button of the field, and what is attached, above the field.
// The state is in image/useAttachedImage.ts.

import { useRef } from 'react'
import { useT } from '../i18n/useT'
import type { Photo } from '../image/useAttachedImage'
import './image-question.css'

function PictureIcon() {
  return (
    <svg viewBox="0 0 24 24" width="17" height="17" fill="none" aria-hidden="true" focusable="false">
      <rect x="4" y="5" width="16" height="14" rx="2" stroke="currentColor" strokeWidth="1.5" />
      <path d="m5 16.5 4.25-4.25 3 3 2.5-2.5L19 17" stroke="currentColor" strokeLinejoin="round" strokeWidth="1.5" />
      <circle cx="14.75" cy="9.25" r="1.25" fill="currentColor" />
    </svg>
  )
}

interface ButtonProps {
  photo: Photo
  disabled: boolean
  onChosen: () => void
}

export function AttachImageButton({ photo, disabled, onChosen }: ButtonProps) {
  const { t } = useT()
  const input = useRef<HTMLInputElement>(null)
  return (
    <>
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        hidden
        aria-label={t.image.attach}
        onChange={(event) => {
          const file = event.target.files?.[0]
          event.target.value = ''   // the same file can be chosen again after « Remove »
          if (!file) return
          void photo.attach(file)
          onChosen()
        }}
      />
      <button type="button" className="image-question__attach" aria-label={t.image.attach} title={t.image.attachHint}
        disabled={disabled} onClick={() => input.current?.click()}>
        <PictureIcon />
      </button>
    </>
  )
}

interface StatusProps {
  photo: Photo
  disabled: boolean
  onRemoved: () => void
}

export function AttachedImageStatus({ photo, disabled, onRemoved }: StatusProps) {
  const { t } = useT()
  const { image, preparing, problem } = photo
  return (
    <>
      {/* Always in the page: a live region that arrives together with its text is often not read */}
      <div className="image-question__live" aria-live="polite">
        {preparing && <p className="image-question__preparing small muted">{t.image.preparing}</p>}
        {image && (
          <div className="image-question__attached">
            <img src={image.dataUrl} alt="" />
            <div className="image-question__text">
              <p className="image-question__name">{t.image.attached(image.name)}</p>
              <p id="chat-image" className="small">{t.image.scope}</p>
              <p className="small muted">{t.image.note}</p>
            </div>
            <button type="button" className="image-question__remove" disabled={disabled} onClick={() => {
              photo.remove()
              onRemoved()
            }}>{t.image.remove}</button>
          </div>
        )}
      </div>
      {problem && (
        <div className="notice notice--error" role="alert">
          <p className="small">{t.image.problems[problem]}</p>
        </div>
      )}
    </>
  )
}
