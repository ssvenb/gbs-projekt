
import Markdown from 'react-markdown'
import type { Message } from '../types/chat'
import { Sources } from './Sources'
import { AgentActivity } from './AgentActivity'

type ChatMessageProps = {
  message: Message
  onSelectSource: (identifier: string) => void
  onSelectMap: () => void
  onSelectTimeline: () => void
}

export function ChatMessage({ message, onSelectSource, onSelectMap, onSelectTimeline }: ChatMessageProps) {
  const isAssistant = message.role === 'assistant'
  const visualization = isAssistant ? message.visualization : undefined
  const hasMap = Boolean(visualization?.map.length)
  const hasTimeline = Boolean(visualization?.timeline.length)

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
    </div>
  )
}
