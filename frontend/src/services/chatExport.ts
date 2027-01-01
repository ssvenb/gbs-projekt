import type { ChatSession } from '../types/chat'

// Export only the frontend contract, including nested metadata. Unknown storage fields
// (for example provider diagnostics or credentials) must not enter the download.
function pick(value: object, keys: string[]) {
  const record = value as Record<string, unknown>
  return Object.fromEntries(keys.filter((key) => record[key] !== undefined).map((key) => [key, record[key]]))
}
const pageKeys = ['total', 'offset', 'limit', 'truncated']
const queryKeys = ['heft', 'date_from', 'date_to', 'limit', 'offset', 'group_by', 'place', 'entity_uuid', 'role', 'include_subentries']
const sourceKeys = ['identifier', 'url', 'exchange_identifier', 'urn', 'date', 'start_date', 'end_date', 'date_uncertain',
  'place', 'place_original', 'place_inferred', 'summary', 'summary_truncated', 'text', 'text_truncated', 'cited']
const sourceTextKeys = ['original_date', 'archival_history', 'verso_note', 'footnotes'] as const

export function exportChat(chat: ChatSession): void {
  const payload = {
    version: 1,
    chat: {
      ...pick(chat, ['id', 'title', 'titleOrigin', 'createdAt', 'updatedAt', 'isLoading']),
      session_id: chat.sessionId,
      messages: chat.messages.map((message) => ({
        ...pick(message, ['id', 'role', 'content', 'reasoning', 'isStreaming', 'completionStatus', 'model', 'durationSeconds']),
        ...(message.usage ? { usage: pick(message.usage, ['input_tokens', 'output_tokens', 'llm_calls']) } : {}),
        ...(message.activities ? { activities: message.activities.map((a) => pick(a, ['id', 'toolName', 'description', 'status', 'arguments', 'summary'])) } : {}),
        ...(message.steps ? { steps: message.steps.map((step) => ({ round: step.round, reasoning: step.reasoning,
          activities: step.activities.map((a) => pick(a, ['id', 'toolName', 'description', 'status', 'arguments', 'summary'])) })) } : {}),
        ...(message.sources ? { sources: message.sources.map((source) => ({
          ...pick(source, sourceKeys),
          ...Object.fromEntries(sourceTextKeys.map((key) => [key, source[key] === null ? null : pick(source[key], ['text', 'truncated'])])),
          entities: source.entities.map((r) => pick(r, ['uuid', 'label', 'type', 'role', 'source'])),
          roles: source.roles.map((r) => pick(r, ['uuid', 'label', 'type', 'role', 'source'])),
          duplicates: source.duplicates,
        })) } : {}),
        ...(message.visualization ? { visualization: {
          map: message.visualization.map.map((result) => ({
            ...pick(result, [...pageKeys, 'without_place']), query: pick(result.query, queryKeys),
            items: result.items.map((item) => pick(item, ['place', 'regesta', 'inferred', 'first_date', 'last_date', 'latitude', 'longitude'])),
          })),
          timeline: message.visualization.timeline.map((result) => ({
            ...pick(result, [...pageKeys, 'total_regesta']), query: pick(result.query, queryKeys),
            items: result.items.map((item) => pick(item, ['group', 'regesta', 'source', 'start_year', 'end_year', 'uncertain'])),
          })),
        } } : {}),
      })),
    },
  }
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  // User titles never become paths or download filenames.
  link.download = `regesta-chat-${chat.id.replace(/[^A-Za-z0-9-]/g, '').slice(0, 64) || 'export'}.json`
  document.body.append(link)
  try {
    link.click()
  } finally {
    link.remove()
    // Let the browser consume the download URL before releasing it.
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
}
