export class ChatRequestError extends Error {
  readonly kind: 'http' | 'network'
  readonly status?: number

  constructor(kind: 'http' | 'network', status?: number, cause?: unknown) {
    super(kind === 'http' ? `Chat request failed with status ${status}` : 'Chat connection failed', { cause })
    this.name = 'ChatRequestError'
    this.kind = kind
    this.status = status
  }
}

const NETWORK = 'Keine Verbindung zum Chat. Prüfe deine Internetverbindung und versuche es erneut.'
const SERVICE = 'Der Chat-Dienst ist gerade nicht verfügbar. Bitte versuche es später erneut.'
const TIMEOUT = 'Die Anfrage hat zu lange gedauert. Bitte versuche es erneut.'
const UNEXPECTED = 'Die Antwort konnte nicht erstellt werden. Bitte versuche es erneut.'

export function friendlyRequestError(error: unknown): string {
  if (error instanceof ChatRequestError) {
    if (error.kind === 'network') return NETWORK
    if (error.status === 408 || error.status === 504) return TIMEOUT
    if (error.status === 502 || error.status === 503) return SERVICE
  }
  if (error && typeof error === 'object' && 'name' in error) {
    if (error.name === 'TimeoutError') return TIMEOUT
    if (error.name === 'AbortError') return 'Die Anfrage wurde abgebrochen.'
  }
  return UNEXPECTED
}

export function friendlyStreamError(message: unknown): string {
  if (typeof message === 'string' && (
    message.startsWith('Der KI-Dienst ist derzeit nicht verfügbar.') ||
    message.startsWith('Der Regestendienst ist derzeit nicht verfügbar.')
  )) return SERVICE
  return UNEXPECTED
}
