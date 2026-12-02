// Mirrors docs/API_CONTRACT.md, section « Balance sheet analysis API ».

export type Status = 'vide' | 'en_cours' | 'terminee'
export type FindingType = 'bon' | 'mauvais' | 'action'
export type PendingStatus = 'en attente' | 'approuvée' | 'rejetée'

export interface Finding {
  texte: string
  source: string
  source_affichee: string
  chiffre: string | null
  formule: string | null
  agent: string
  fictive: boolean
}

export interface FindingGroup {
  type: FindingType
  title: string
  findings: Finding[]
}

export interface PendingAction {
  index: number
  agent: string
  tool: string
  arguments: string
  status: PendingStatus
}

export interface TraceStep {
  number: number
  agent: string
  event: string
  tool: string
  arguments: string
  duration_ms: number
}

export interface Result {
  saved: boolean
  saved_notice: string | null
  error: { code: string; message: string } | null
  incomplete: boolean
  fictitious_agents: string[]
  fictitious_notice: string | null
  answer: string
  groups: FindingGroup[]
  pending: PendingAction[]
  report_available: boolean
  can_save: boolean
  trace: TraceStep[]
  trace_problems: string[]
  llm_calls: number
  total_tokens: number
  documents: { name: string; pages: number }[]
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  text: string
  tools?: string[]
}

export interface ChatState {
  available: boolean
  reason: string | null
  busy: boolean
  document_readable: boolean
  max_chars: number
  messages: ChatMessage[]
}

export interface ChatReply {
  answer: ChatMessage
  messages: ChatMessage[]
  llm_calls: number
  total_tokens: number
}

export interface View {
  status: Status
  elapsed_s: number
  document: { name: string } | null
  // `tools`: the tools the model asked for in its answer; absent while the call runs
  progress: { agent: string; call_number: number; tools?: string[] }[]
  result: Result | null
}
