
import Markdown from 'react-markdown'
import type { Message, TokenUsage } from '../types/chat'
import { Sources } from './Sources'
import { AgentActivity } from './AgentActivity'

type ChatMessageProps = {
  message: Message
  showTokenUsage: boolean
  onSelectSource: (identifier: string) => void
  onSelectMap: () => void
  onSelectTimeline: () => void
}

const germanNumber = new Intl.NumberFormat('de-DE')

function formatTokenCount(value: number | null) {
  return value === null ? 'Unbekannt' : germanNumber.format(value)
}

function formatTokenUsage(usage: TokenUsage) {
  const callLabel = usage.llm_calls === 1 ? 'LLM-Aufruf' : 'LLM-Aufrufe'
  return [
    `${formatTokenCount(usage.input_tokens)} Input-Tokens`,
    `${formatTokenCount(usage.output_tokens)} Output-Tokens`,
    `${germanNumber.format(usage.llm_calls)} ${callLabel}`,
  ].join(' · ')
}

export function ChatMessage({ message, showTokenUsage, onSelectSource, onSelectMap, onSelectTimeline }: ChatMessageProps) {
  const isAssistant = message.role === 'assistant'
  const visualization = isAssistant ? message.visualization : undefined
  const hasMap = Boolean(visualization?.map.length)
  const hasTimeline = Boolean(visualization?.timeline.length)
  const canShowUsage = showTokenUsage && isAssistant && !message.isStreaming &&
    message.completionStatus === 'completed' && message.content.trim() !== ''
  const hasDuration = isAssistant && !message.isStreaming &&
    typeof message.durationSeconds === 'number' && Number.isFinite(message.durationSeconds) && message.durationSeconds >= 0
  const metadataParts = [
    ...(hasDuration ? [`${new Intl.NumberFormat('de-DE', { maximumFractionDigits: 1, minimumFractionDigits: 1 }).format(message.durationSeconds!)} s`] : []),
    ...(canShowUsage && message.usage ? [formatTokenUsage(message.usage)] : []),
  ]

  return (
    <div className={`message ${message.role}`}>
      {isAssistant && (
        <AgentActivity
          reasoning={message.reasoning}
          activities={message.activities}
          isStreaming={message.isStreaming}
        />
      )}

      {message.content ? (
        <div className="message-answer">
          {isAssistant ? (
            <Markdown
              skipHtml
              disallowedElements={['img']}
              components={{
                a: ({ href, children }) => message.sources?.some((source) => source.url === href)
                  ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
                  : <>{children}</>,
              }}
            >
              {message.content}
            </Markdown>
          ) : (
            <p>{message.content}</p>
          )}
          {message.isStreaming && (
            <span className="streaming-cursor">▍</span>
          )}
        </div>
      ) : message.isStreaming ? (
        <p className="message-loading">
          Antwort wird erstellt...
        </p>
      ) : null}

      {isAssistant && (
        <Sources sources={message.sources ?? []} onSelect={onSelectSource} />
      )}
      {(hasMap || hasTimeline) && (
        <div className="message-visualization-links">
          {hasMap && <button type="button" className="source-link" onClick={onSelectMap}>Karte anzeigen</button>}
          {hasTimeline && <button type="button" className="source-link" onClick={onSelectTimeline}>Zeitleiste anzeigen</button>}
        </div>
      )}
      {metadataParts.length > 0 && <p className="message-token-usage">{metadataParts.join(' · ')}</p>}
    </div>
  )
}
