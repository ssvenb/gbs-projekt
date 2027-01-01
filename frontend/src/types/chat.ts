
import type { Source } from './source'
import type { AgentActivity } from './agent'
import type { Visualization } from './visualization'

export interface TokenUsage {
  input_tokens: number | null
  output_tokens: number | null
  llm_calls: number
}

export type AgentStep = {
  round: number
  reasoning: string
  activities: AgentActivity[]
}

export type Message = {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources?: Source[]
  reasoning?: string
  activities?: AgentActivity[]
  steps?: AgentStep[]
  visualization?: Visualization
  isStreaming?: boolean
  completionStatus?: 'completed' | 'failed'
  model?: string
  durationSeconds?: number
  usage?: TokenUsage
}

export type ChatSession = {
  id: string
  sessionId: string
  title: string
  titleOrigin?: 'provisional' | 'automatic' | 'manual'
  createdAt: string
  updatedAt: string
  messages: Message[]
  isLoading: boolean
}
