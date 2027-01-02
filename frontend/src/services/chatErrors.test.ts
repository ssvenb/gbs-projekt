import { describe, expect, it } from 'vitest'
import { ChatRequestError, friendlyRequestError, friendlyStreamError } from './chatErrors'

describe('student-facing chat errors', () => {
  it('distinguishes connection, service and timeout failures by reliable transport signals', () => {
    expect(friendlyRequestError(new ChatRequestError('network'))).toMatch(/Keine Verbindung/)
    for (const status of [502, 503]) expect(friendlyRequestError(new ChatRequestError('http', status))).toMatch(/nicht verfügbar/)
    for (const status of [408, 504]) expect(friendlyRequestError(new ChatRequestError('http', status))).toMatch(/zu lange gedauert/)
    expect(friendlyRequestError(new DOMException('secret detail', 'TimeoutError'))).toMatch(/zu lange gedauert/)
  })

  it('uses a safe fallback for unexpected errors and unknown server text', () => {
    expect(friendlyRequestError(new ChatRequestError('http', 500))).toMatch(/Antwort konnte nicht erstellt/)
    expect(friendlyRequestError(new Error('private stack detail'))).not.toContain('private')
    expect(friendlyStreamError('private database detail')).toMatch(/Antwort konnte nicht erstellt/)
    expect(friendlyStreamError(null)).toMatch(/Antwort konnte nicht erstellt/)
  })

  it('recognizes the existing backend service messages without exposing extra details', () => {
    expect(friendlyStreamError('Der KI-Dienst ist derzeit nicht verfügbar. Bitte versuche es später erneut.')).toMatch(/nicht verfügbar/)
    expect(friendlyStreamError('Der Regestendienst ist derzeit nicht verfügbar. secret')).not.toContain('secret')
    expect(friendlyRequestError(new DOMException('secret detail', 'AbortError'))).toBe('Die Anfrage wurde abgebrochen.')
  })
})
