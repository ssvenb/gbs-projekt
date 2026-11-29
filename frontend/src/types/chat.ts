import type { Source } from "./source"

export type Message = {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources?: Source[]
}