
import { useRef, useState } from 'react'
import Markdown from 'react-markdown'
import type { Message, TokenUsage } from '../types/chat'
import { AgentActivity } from './AgentActivity'
import { inlineCitations } from './inlineCitations'

type ChatMessageProps = {
  message: Message
  showTokenUsage: boolean
  showAgentActivity: boolean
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

export function ChatMessage({ message, showTokenUsage, showAgentActivity, onSelectSource, onSelectMap, onSelectTimeline }: ChatMessageProps) {
  const answerRef = useRef<HTMLDivElement>(null)
  const [copyStatus, setCopyStatus] = useState('')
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

  async function copyAnswer() {
    const answer = (answerRef.current?.innerText ?? answerRef.current?.textContent ?? message.content).trim()
    const citations = (message.sources ?? []).filter((source) => source.cited)
      .map((source) => source.url ? `${source.identifier} (${source.url})` : source.identifier)
    try {
      await navigator.clipboard.writeText([answer, ...citations].filter(Boolean).join('\n\n'))
      setCopyStatus('Antwort kopiert.')
    } catch { setCopyStatus('Antwort konnte nicht kopiert werden.') }
  }

  return (
    <div className={['message', message.role, message.id === 'welcome' ? 'welcome' : '',
      message.isStreaming ? 'streaming' : '', message.completionStatus === 'failed' ? 'failed' : ''].filter(Boolean).join(' ')}>
      {message.content ? (
        <div className="message-answer" ref={answerRef}>
          {isAssistant ? (
            <Markdown
              skipHtml
              disallowedElements={['img']}
              remarkPlugins={[[inlineCitations, message.sources ?? []]]}
              components={{
                a: ({ href, children }) => {
                  const source = message.sources?.find((item) => href === `#source-citation-${encodeURIComponent(item.identifier)}`)
                  if (source) {
                    return <button type="button" className="source-link" onClick={() => onSelectSource(source.identifier)} aria-label={`${source.identifier} in Quellenansicht anzeigen`}>{children}</button>
                  }
                  return message.sources?.some((source) => source.url === href)
                    ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
                    : <>{children}</>
                },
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

      {isAssistant && showAgentActivity && (
        <AgentActivity
          key={message.isStreaming ? 'streaming' : 'completed'}
          reasoning={message.reasoning}
          steps={message.steps}
          activities={message.activities}
          isStreaming={message.isStreaming}
        />
      )}

      {isAssistant && !message.isStreaming && message.content && message.id !== 'welcome' && (
        <button type="button" className="answer-copy" onClick={() => void copyAnswer()}>Antwort kopieren</button>
      )}
      {copyStatus && <span role="status" className="copy-status">{copyStatus}</span>}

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
