// UX-12: the image of a paste. Null when there is none, or when a text comes with it: cells copied from a spreadsheet bring
// their picture too, and what the user wants in his question is the text. A file copied with its name is still a file.
export function pastedImage(clipboard: DataTransfer): File | null {
  const image = [...clipboard.files].find((file) => file.type.startsWith('image/'))
  const text = clipboard.getData('text/plain').trim()
  return image && (!text || text === image.name) ? image : null
}
