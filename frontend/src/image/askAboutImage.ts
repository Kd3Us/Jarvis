// REV-02: a question about the attached image. A separate call answers: it does not know the analysis (D62).

import { post } from '../api'
import type { ChatReply } from '../types'

export const askAboutImage = (question: string, dataUrl: string): Promise<ChatReply> =>
  post<ChatReply>('/api/analysis/chat/image', { 'Content-Type': 'application/json' },
    JSON.stringify({ question, image: dataUrl }))
