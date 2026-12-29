// The hour when Echo deletes the analysis (`expires_at`, QUA-05), seen from the screen.

import { useEffect, useState } from 'react'

const MINUTE_MS = 60_000
const WARNING_MS = 60 * MINUTE_MS   // UX-06: the user is told one hour before

// What is left before `deadline`, by the clock that went the furthest, like age_seconds on the server: the date also counts
// the sleep of the computer, the other clock ignores a change of the date
export function countdown(deadline: number): () => number {
  const started = performance.now()
  const allowed = deadline - Date.now()
  return () => Math.min(deadline - Date.now(), allowed - (performance.now() - started))
}

// Whole minutes left during the last hour, else null. Looked at again when it changes, and every minute at least: a long
// timer can stop while the computer sleeps
export function useMinutesLeft(expiresAt: string | null): number | null {
  const [told, setTold] = useState<{ expiresAt: string | null; minutes: number | null }>({ expiresAt: null, minutes: null })
  useEffect(() => {
    const left = countdown(Date.parse(expiresAt ?? ''))
    let timer = 0
    const tell = () => {
      const now = left()   // NaN without a date: nothing is told
      setTold({ expiresAt, minutes: now <= WARNING_MS ? Math.max(0, Math.ceil(now / MINUTE_MS)) : null })
      if (now > 0) timer = window.setTimeout(tell, now > WARNING_MS ? Math.min(now - WARNING_MS + 1, MINUTE_MS) : now % MINUTE_MS + 1)
    }
    timer = window.setTimeout(tell)
    return () => window.clearTimeout(timer)
  }, [expiresAt])
  return told.expiresAt === expiresAt ? told.minutes : null   // never those of the analysis before
}
