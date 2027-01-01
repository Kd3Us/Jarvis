// REV-02 (D62): the image is drawn again in the browser before it leaves it: 2,048 px at most, in JPEG. It is lighter to
// send, and what the file hides (the place, the date, the device) stays on this computer. No dependency: a canvas.

import { fittedSize } from './size'

export const MAX_FILE_BYTES = 30 * 1024 * 1024
const QUALITY = 0.85

export type ImageProblem = 'too_heavy' | 'unreadable'

export interface AttachedImage {
  name: string
  dataUrl: string
}

export async function prepareImage(file: File): Promise<AttachedImage | ImageProblem> {
  if (file.size > MAX_FILE_BYTES) return 'too_heavy'
  try {
    const picture = await createImageBitmap(file)   // turned the right way up, as the photo says
    const { width, height } = fittedSize(picture.width, picture.height)
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const pen = canvas.getContext('2d')
    if (!pen) return 'unreadable'
    pen.fillStyle = '#ffffff'   // JPEG has no transparency: it would become black
    pen.fillRect(0, 0, width, height)
    pen.imageSmoothingQuality = 'high'
    pen.drawImage(picture, 0, 0, width, height)
    picture.close()
    const dataUrl = canvas.toDataURL('image/jpeg', QUALITY)
    return dataUrl.startsWith('data:image/jpeg;base64,') ? { name: file.name, dataUrl } : 'unreadable'
  } catch {
    return 'unreadable'   // not an image, or a format this browser does not know (HEIC)
  }
}
