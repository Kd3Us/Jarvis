import type { FindingType } from '../types'

// Accounting signs: + for good, − for bad, an empty box for a thing to do.
// Always paired with the word of SIGN_LABEL (labels.ts).
export function Sign({ type }: { type: FindingType }) {
  return (
    <span className={`sign sign--${type}`} aria-hidden="true">
      <svg viewBox="0 0 20 20" width="20" height="20" focusable="false">
        {type === 'bon' && <path d="M10 3.5v13M3.5 10h13" />}
        {type === 'mauvais' && <path d="M3.5 10h13" />}
        {type === 'action' && <rect x="3.5" y="3.5" width="13" height="13" rx="1" />}
      </svg>
    </span>
  )
}
