// REV-02 (D62): enough for any model we know, without paying more. A model can make the image smaller still: for a whole page
// with small print, a photo taken closer is better read.
export const LONGEST_SIDE = 2048

export interface Size {
  width: number
  height: number
}

// The same proportions, never larger than the original
export function fittedSize(width: number, height: number, longest = LONGEST_SIDE): Size {
  const ratio = Math.min(1, longest / Math.max(width, height))
  return { width: Math.max(1, Math.round(width * ratio)), height: Math.max(1, Math.round(height * ratio)) }
}
