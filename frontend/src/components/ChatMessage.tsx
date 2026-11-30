
import type { Message } from '../types/chat'
import { Sources } from './Sources'
import { AgentActivity } from './AgentActivity'

type ChatMessageProps = {
  message: Message
}

export function ChatMessage({ message }: ChatMessageProps) {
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
        <p>
          {message.content}
          {message.isStreaming && (
            <span className="streaming-cursor">▍</span>
          )}
        </p>
      ) : message.isStreaming ? (
        <p className="message-loading">
          Antwort wird erstellt...
        </p>
      ) : null}

      {isAssistant && (
        <Sources sources={message.sources ?? []} />
      )}
    </div>
  )
}
