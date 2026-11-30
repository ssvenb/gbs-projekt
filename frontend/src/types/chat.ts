
import type { Source } from './source'
import type { AgentActivity } from './agent'
import type { Visualization } from './visualization'

export type Message = {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources?: Source[]
  reasoning?: string
  activities?: AgentActivity[]
  visualization?: Visualization | null
  isStreaming?: boolean
}
