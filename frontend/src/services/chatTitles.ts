export const MAX_CHAT_TITLE_LENGTH = 60

export function normalizeChatTitle(value: string): string {
  return value.trim().replace(/\s+/g, ' ').slice(0, MAX_CHAT_TITLE_LENGTH).trim()
}

export function automaticChatTitle(question: string): string {
  const compact = question.trim().replace(/\s+/g, ' ')
    .replace(/^(?:bitte\s+)?(?:erkläre|beschreibe|zeige)(?:\s+mir)?\s+/i, '')
    .replace(/[?!.]+$/, '')
  if (compact.length <= MAX_CHAT_TITLE_LENGTH) return compact || 'Neuer Chat'
  const prefix = compact.slice(0, MAX_CHAT_TITLE_LENGTH - 1)
  const lastSpace = prefix.lastIndexOf(' ')
  return `${lastSpace > 30 ? prefix.slice(0, lastSpace) : prefix}…`
}
