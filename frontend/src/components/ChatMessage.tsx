
import Markdown from 'react-markdown'
import type { Message } from '../types/chat'
import { Sources } from './Sources'
import { AgentActivity } from './AgentActivity'

type ChatMessageProps = {
  message: Message
  onSelectSource: (identifier: string) => void
  onSelectMap: () => void
}

export function ChatMessage({ message, onSelectSource, onSelectMap }: ChatMessageProps) {
  const isAssistant = message.role === 'assistant'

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
      {isAssistant && Boolean(message.visualization?.map.length) && (
        <button type="button" className="source-link message-map-link" onClick={onSelectMap}>Karte anzeigen</button>
      )}
    </div>
  )
}
