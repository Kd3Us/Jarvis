// REV-02: the image attached to the question. It stays until the user removes it, so the next questions are about it too.
// It is kept here only, in the memory of the page: the API never keeps it (D62).

import { useRef, useState } from 'react'
import { prepareImage } from './prepareImage'
import type { AttachedImage, ImageProblem } from './prepareImage'

export interface Photo {
  image: AttachedImage | null
  preparing: boolean
  problem: ImageProblem | null
  attach: (file: File) => Promise<void>
  remove: () => void
}

export function useAttachedImage(): Photo {
  const [image, setImage] = useState<AttachedImage | null>(null)
  const [preparing, setPreparing] = useState(false)
  const [problem, setProblem] = useState<ImageProblem | null>(null)
  const turn = useRef(0)   // only the last file chosen counts

  function remove() {
    turn.current += 1
    setImage(null)
    setPreparing(false)
    setProblem(null)
  }

  async function attach(file: File) {
    remove()
    const mine = turn.current
    setPreparing(true)
    const result = await prepareImage(file)
    if (mine !== turn.current) return
    setPreparing(false)
    if (typeof result === 'string') setProblem(result)
    else setImage(result)
  }

  return { image, preparing, problem, attach, remove }
}
