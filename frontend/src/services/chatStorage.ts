import type { ChatSession, AgentStep } from '../types/chat'

export const CHAT_STORAGE_KEY = 'regesta-chatbot.chats.v1'
export const STORAGE_WARNING = 'Chats können derzeit nicht gespeichert werden. Du kannst weiterchatten; Änderungen gehen beim Neuladen verloren.'
export const INTERRUPTED_MESSAGE = 'Die Anfrage wurde durch das Neuladen unterbrochen. Bitte versuche es erneut.'
export type ChatSnapshot = { version: 1; chats: ChatSession[]; activeId: string }

type Check = (value: unknown) => boolean
const text: Check = (v) => typeof v === 'string'
const bool: Check = (v) => typeof v === 'boolean'
const number: Check = (v) => typeof v === 'number' && Number.isFinite(v)
const count: Check = (v) => number(v) && Number.isSafeInteger(v) && (v as number) >= 0
const nullable = (check: Check): Check => (v) => v === null || check(v)
const optional = (check: Check): Check => (v) => v === undefined || check(v)
const array = (check: Check): Check => (v) => Array.isArray(v) && v.every(check)
const choices = (...values: unknown[]): Check => (v) => values.includes(v)
const object = (fields: Record<string, Check>): Check => (v) =>
  v !== null && typeof v === 'object' && !Array.isArray(v) &&
  Object.entries(fields).every(([key, check]) => check((v as Record<string, unknown>)[key]))
const id: Check = (v) => typeof v === 'string' && /^[A-Za-z0-9-]{8,64}$/.test(v)
const date: Check = (v) => typeof v === 'string' && Number.isFinite(Date.parse(v))
const sourceText = nullable(object({ text, truncated: bool }))
const role = object({ uuid: nullable(text), label: nullable(text), type: nullable(text), role: nullable(text), source: text })
const source = object({
  identifier: text, url: nullable(text), exchange_identifier: nullable(text), urn: nullable(text),
  date: nullable(text), start_date: nullable(text), end_date: nullable(text), date_uncertain: nullable(bool),
  place: nullable(text), place_original: nullable(text), place_inferred: nullable(bool),
  summary: nullable(text), summary_truncated: nullable(bool), text: nullable(text), text_truncated: nullable(bool),
  original_date: sourceText, archival_history: sourceText, verso_note: sourceText, footnotes: sourceText,
  entities: array(role), roles: array(role), duplicates: array(text), cited: bool,
})
const page = { total: count, offset: count, limit: count, truncated: bool }
const query = { heft: nullable(text), date_from: nullable(text), date_to: nullable(text), limit: count, offset: count }
const profileLink = object({ qid: text, label: nullable(text), url: text })
const externalProfile = object({
  source: object({ name: choices('Wikidata'), external: choices(true), url: text, license: text, note: text }),
  profile: object({
    qid: text, kind: choices('person', 'place', 'other'), label: nullable(text), description: nullable(text),
    url: text, wikipedia: nullable(text), image: nullable(text), gnd: nullable(text),
    birth: nullable(text), death: nullable(text),
    birth_place: array(profileLink), death_place: array(profileLink),
    positions: array(object({ qid: text, label: nullable(text), url: text, start: nullable(text), end: nullable(text) })),
    occupations: array(profileLink), father: array(profileLink), mother: array(profileLink),
    spouses: array(profileLink), children: array(profileLink), country: array(profileLink),
    located_in: array(profileLink), latitude: nullable(number), longitude: nullable(number),
  }),
})
const network = object({
  query: object({ heft: nullable(text), date_from: nullable(text), date_to: nullable(text),
    entity_uuid: nullable(text), include_subentries: bool, roles: nullable(array(text)),
    min_weight: count, limit: count }),
  nodes: array(object({ uuid: text, label: nullable(text), pagerank: nullable(number),
    degree: nullable(count), community: nullable(number) })),
  edges: array(object({ source: text, target: text, weight: count,
    regesta: array(object({ identifier: text, exchangeIdentifier: nullable(text), urn: nullable(text), url: nullable(text) })),
    roles: array(object({ source_role: text, source_origin: choices('llm', 'register'),
      target_role: text, target_origin: choices('llm', 'register'), count })) })),
  communities: array(object({ id: number, size: count, top_members: array(text) })),
  stats: object({ persons: count, pairs: count, communities: count }),
})
const visualization = object({
  map: array(object({ ...page, query: object(query), without_place: count,
    items: array(object({ place: text, regesta: count, inferred: count, first_date: nullable(text),
      last_date: nullable(text), latitude: nullable(number), longitude: nullable(number) })) })),
  timeline: array(object({ ...page, total_regesta: count,
    query: object({ ...query, group_by: choices('year', 'decade'), place: nullable(text),
      entity_uuid: nullable(text), role: optional(nullable(text)), include_subentries: bool }),
    items: array(object({ group: text, regesta: count, source: nullable(text), start_year: nullable(number),
      end_year: nullable(number), uncertain: nullable(bool) })) })),
  profile: optional(array(externalProfile)),
  network: optional(array(network)),
})
const activity = object({ id: text, toolName: text, description: optional(text), status: choices('running', 'success', 'error') })
const step = object({ round: count, reasoning: text, activities: array(activity) })
const message = object({
  id: text, role: choices('user', 'assistant'), content: text, reasoning: optional(text),
  model: optional(text), durationSeconds: optional((v) => number(v) && (v as number) >= 0),
  isStreaming: optional(bool), completionStatus: optional(choices('completed', 'failed')),
  sources: optional(array(source)), visualization: optional(visualization),
  activities: optional(array(activity)), steps: optional(array(step)),
  usage: optional(object({ input_tokens: nullable(count), output_tokens: nullable(count), llm_calls: count })),
})
const chat = object({ id, sessionId: id, title: text, titleOrigin: optional(choices('provisional', 'automatic', 'manual')), createdAt: date, updatedAt: date, messages: array(message), isLoading: bool })

export function restoreChats(): { snapshot: ChatSnapshot | null; warning: string | null; disabled: boolean } {
  let raw: string | null
  try {
    raw = window.localStorage.getItem(CHAT_STORAGE_KEY)
  } catch {
    return { snapshot: null, warning: STORAGE_WARNING, disabled: true }
  }
  if (raw === null) return { snapshot: null, warning: null, disabled: false }
  try {
    const value: unknown = JSON.parse(raw)
    if (!object({ version: choices(1), chats: array(chat), activeId: text })(value)) throw new Error('Invalid snapshot')
    const snapshot = value as ChatSnapshot
    if (!snapshot.chats.length || new Set(snapshot.chats.map((c) => c.id)).size !== snapshot.chats.length ||
        new Set(snapshot.chats.map((c) => c.sessionId)).size !== snapshot.chats.length ||
        snapshot.chats.some((c) => new Set(c.messages.map((m) => m.id)).size !== c.messages.length)) throw new Error('Invalid IDs')
    snapshot.activeId = snapshot.chats.some((c) => c.id === snapshot.activeId) ? snapshot.activeId : snapshot.chats[0].id
    snapshot.chats = snapshot.chats.map((c) => ({ ...c, isLoading: false, messages: c.messages.map((m, index) => {
      const interrupted = m.role === 'assistant' && (m.isStreaming || m.activities?.some((a) => a.status === 'running') ||
        (c.isLoading && index === c.messages.length - 1))
      const cleanActivity = (a: NonNullable<typeof m.activities>[number]) => ({ ...a,
        arguments: a.arguments && typeof a.arguments === 'object' && !Array.isArray(a.arguments) ? a.arguments : undefined,
        summary: a.summary && typeof a.summary === 'object' && !Array.isArray(a.summary) ? a.summary : undefined,
      })
      const clean = { ...m, activities: m.activities?.map(cleanActivity),
        steps: m.steps?.map((step: AgentStep) => ({ ...step, activities: step.activities.map(cleanActivity) })) }
      return interrupted ? { ...clean, isStreaming: false, completionStatus: 'failed' as const,
        content: [m.content, INTERRUPTED_MESSAGE].filter(Boolean).join('\n\n'),
        activities: clean.activities?.map((a) => a.status === 'running' ? { ...a, status: 'error' as const } : a),
        steps: clean.steps?.map((step) => ({ ...step, activities: step.activities.map((a) => a.status === 'running' ? { ...a, status: 'error' as const } : a) })) } : clean
    }) }))
    return { snapshot, warning: null, disabled: false }
  } catch {
    // Keep incompatible data intact until the user deliberately reloads with a compatible app.
    return { snapshot: null, warning: 'Gespeicherte Chats konnten nicht geladen werden. Neue Chats werden vorerst nicht gespeichert.', disabled: true }
  }
}
