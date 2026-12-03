// What the « analysis in progress » screen says, built only from the real progress events of the API
// (agent of each model call, and the tools it asked for once the model answered). Nothing here
// announces a step before it happens, and no figure is shown: none is known while it runs.

import type { Dictionary } from './i18n/dictionary'
import type { View } from './types'

type Step = View['progress'][number]

const ORCHESTRATOR = 'orchestrateur'
const AGENT_TOOL_PREFIX = 'agent_'

const READ_TOOLS = new Set(['lister_documents', 'lire_document'])

// The specialists, in the order they run (names sent by the API)
const SPECIALISTS = ['bilan', 'interne', 'benchmark', 'synthese']

const isSpecialist = (agent: string) => SPECIALISTS.includes(agent)

// « agent_interne » requested by the orchestrator → « interne »
function delegatedTo(step: Step): string | null {
  const tool = (step.tools ?? []).find((t) => t.startsWith(AGENT_TOOL_PREFIX))
  if (!tool) return null
  const agent = tool.slice(AGENT_TOOL_PREFIX.length)
  return isSpecialist(agent) ? agent : null
}

// The specialist at work now, or null (orchestrator thinking, or nothing yet)
function currentSpecialist(progress: Step[]): string | null {
  const last = progress[progress.length - 1]
  if (!last) return null
  if (last.agent === ORCHESTRATOR) return delegatedTo(last)
  return isSpecialist(last.agent) ? last.agent : null
}

// Phrase of a specialist just handed the work by the orchestrator: what it does first
function startPhrase(agent: string, t: Dictionary): string {
  return agent === 'bilan' ? t.narration.read : t.narration.agentPhrase[agent]
}

export function currentPhrase(progress: Step[], t: Dictionary): string {
  const phrases = t.narration
  const last = progress[progress.length - 1]
  if (!last) return phrases.start
  const tools = last.tools ?? []

  if (last.agent === ORCHESTRATOR) {
    const next = delegatedTo(last)
    if (next) return startPhrase(next, t)
    return progress.some((s) => isSpecialist(s.agent)) ? phrases.review : phrases.start
  }
  if (last.agent === 'bilan') {
    if (tools.includes('calculer')) return phrases.compute
    if (tools.some((tool) => READ_TOOLS.has(tool))) return phrases.read
  }
  return phrases.agentPhrase[last.agent] ?? phrases.unknown
}

// The specialists that ran and handed over, in order of first appearance. « Done » means the
// step ended, not that it succeeded: an incomplete analysis is said on the results screen.
export function finishedSteps(progress: Step[], t: Dictionary): string[] {
  const current = currentSpecialist(progress)
  const seen: string[] = []
  for (const step of progress) {
    if (isSpecialist(step.agent) && !seen.includes(step.agent)) seen.push(step.agent)
  }
  return seen.filter((agent) => agent !== current).map((agent) => t.narration.doneLabel[agent])
}
