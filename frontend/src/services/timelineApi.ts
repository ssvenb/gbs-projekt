import type { TimelineLookupRequest, TimelineLookupResponse } from '../types/visualization'

export type LookupRegesta = (request: TimelineLookupRequest, signal: AbortSignal) => Promise<TimelineLookupResponse>

export const ENTITY_SCOPE_MESSAGE = 'Für diese Abfrage mit Registerfilter ist die Regestensuche nach Zeitgruppe derzeit nicht verfügbar.'

export class TimelineLookupError extends Error {}

async function lookupError(response: Response) {
  // FastAPI validation errors use a list in detail. Lookup errors use a code and message.
  const body: unknown = await response.json().catch(() => null)
  const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null
  const code = detail && typeof detail === 'object' && 'code' in detail ? detail.code : null

  switch (response.status) {
    case 409:
      return 'Die Anzahl der gefundenen Regesten stimmt nicht mit der Zeitgruppe überein.'
    case 422:
      if (code === 'unsupported_entity_scope') return ENTITY_SCOPE_MESSAGE
      if (code === 'candidate_limit_exceeded') return 'Die ursprüngliche Abfrage umfasst zu viele Regesten für eine vollständige Suche.'
      return 'Die Auswahl ist ungültig. Wähle eine andere Zeitgruppe.'
    case 502:
      if (code === 'inconsistent_candidate_pages') return 'Die Ergebnisse der Regestensuche sind widersprüchlich.'
      return 'Der Regestenserver konnte die Suche nicht abschließen.'
    case 504:
      return 'Die Regestensuche hat zu lange gedauert. Versuche es erneut.'
    default:
      return 'Die Regestensuche ist derzeit nicht verfügbar.'
  }
}

function matchesSelection<T extends object>(actual: T, expected: T) {
  return actual && (Object.keys(expected) as (keyof T)[]).every((key) => actual[key] === expected[key])
}

export const lookupTimelineRegesta: LookupRegesta = async (request, signal) => {
  const response = await fetch('/api/timeline/regesta', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
    signal,
  })

  if (!response.ok) throw new TimelineLookupError(await lookupError(response))

  const page = await response.json() as TimelineLookupResponse
  const expectedItems = Math.max(0, Math.min(request.limit, request.bucket.regesta - request.offset))
  if (
    !page || !matchesSelection(page.query, request.query) || !matchesSelection(page.bucket, request.bucket) ||
    page.total !== request.bucket.regesta || page.offset !== request.offset || page.limit !== request.limit ||
    !Array.isArray(page.items) || page.items.length !== expectedItems ||
    page.truncated !== (request.offset + expectedItems < page.total) ||
    !page.items.every((item) => typeof item?.identifier === 'string')
  ) {
    throw new TimelineLookupError('Die Regestensuche hat unvollständige oder widersprüchliche Ergebnisse geliefert.')
  }

  return page
}
