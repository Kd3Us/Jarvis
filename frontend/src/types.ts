// Mirrors docs/API_CONTRACT.md, section « Balance sheet analysis API » (v1) and
// « Analysis contract v2 (CTR-02) » (v2).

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
  // UX-10: the DAT-04 indicator of the finding (an action: the one it targets), or null.
  // Absent from an older API or saved file.
  indicator_id?: string | null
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
  // QUA-01 journal: absent from the v2 fixture and from an older API
  attempt?: number
  error_code?: string | null
}

// Fields shared by the v1 result and the v2 result (CTR-02: « unchanged from v1 »)
interface ResultCommon {
  saved: boolean
  saved_notice: string | null
  error: { code: string; message: string } | null
  incomplete: boolean
  fictitious_agents: string[]
  fictitious_notice: string | null
  answer: string
  report_available: boolean
  can_save: boolean
  trace: TraceStep[]
  trace_problems: string[]
  llm_calls: number
  total_tokens: number
  documents: { name: string; pages: number }[]
}

// v1: what the API serves by default, and to this screen when a result has no computed figure (INT-01)
export interface Result extends ResultCommon {
  groups: FindingGroup[]
  pending: PendingAction[]
}

// --- v2 (CTR-02, docs/API_CONTRACT.md « Analysis contract v2 »): asked for by api.ts with
// `?contract=2` (INT-01) -----------------------------------------------------------------------

export type FindingKind = 'good' | 'bad' | 'action'

export type SourceV2 =
  | { type: 'balance_sheet'; document: string; page: number; label: string; fictitious: boolean }
  | { type: 'internal'; document: string; locator: string; fictitious: boolean }
  | {
    type: 'external'
    provider: string
    dataset: string
    locator: string
    data_date: string
    retrieved_at: string
    fictitious: boolean
  }
  | { type: 'finding'; finding_id: string; fictitious: boolean }
  | { type: 'none'; reason: string }

export type FindingOrigin = 'extracted' | 'computed' | 'ai'

type SourceOf<T extends SourceV2['type']> = Extract<SourceV2, { type: T }>

// CTR-02 « Inputs »: the values `value` is made of (period null: the date is source.data_date)
export type InputV2 =
  | { field: string; period: 'n' | 'n_minus_1'; value: number; source: SourceOf<'balance_sheet'> }
  | { field: string; period: 'n' | 'n_minus_1'; value: number; source: SourceOf<'internal'> }
  | { field: string; period: null; value: number; source: SourceOf<'external'> }

// DAT-08 « Numbers of the text »: start and end count code points (Python), not UTF-16 units
export interface TextNumberV2 {
  text: string
  start: number
  end: number
  value: number
  unit: string | null
  status: 'sourced' | 'no_source' | 'ambiguous'
  source_refs: number[]
  reason: string | null
}

export interface FindingV2 {
  id: string
  agent: string
  kind: FindingKind
  origin: FindingOrigin
  text: string
  indicator_id: string | null
  value: { number: number; unit: string } | null
  formula_latex: string | null
  inputs: InputV2[]
  assumptions: string[]
  sources: SourceV2[]
  fictitious: boolean
  // INT-01: only without `value`, the figure as a sentence in French (report/model.ts checks it)
  figure_text?: string
  // Read as sent: report/model.ts checks each entry before using it as a TextNumberV2
  text_numbers?: unknown[]
}

export interface LimitV2 {
  code: string
  text: string
  indicator_id?: string
  fields?: string[]
}

export interface PendingActionV2 {
  index: number
  agent: string
  tool: string
  arguments: string
  status: 'pending' | 'approved' | 'rejected'
  finding_ids: string[]
}

export interface ResultV2 extends ResultCommon {
  contract_version: '2.0.0'
  findings: FindingV2[]
  limits: LimitV2[]
  pending_actions: PendingActionV2[]
}

export type AnyResult = Result | ResultV2

export interface ChatMessage {
  role: 'user' | 'assistant'
  text: string
  tools?: string[]
  restored?: boolean   // UX-05: read in a project file. The model never gets it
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
  // `viewable` (UX-04): the API still has the PDF, so a source can open its page. Absent: it has not
  document: { name: string; viewable?: boolean } | null
  // `tools`: the tools the model asked for in its answer; absent while the call runs.
  // `agent` is « extraction » (INT-01) while the tables of the document are read, before the agents
  progress: { agent: string; call_number: number; tools?: string[] }[]
  // v2 or v1 from the API (api.ts); v2 from the development fixture (dev/fixture.ts)
  result: AnyResult | null
  // QUA-05: when the server deletes everything (ISO 8601, UTC); null or absent: nothing to delete
  expires_at?: string | null
}

// GET /api/privacy (QUA-05): what the notice of the upload screen needs
export interface Service {
  name: string
  policy_url: string
}

export interface PrivacyFacts {
  retention_hours: number
  text_provider: Service | null
  voice_provider: Service
}
