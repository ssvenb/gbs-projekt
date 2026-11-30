
import type { Message } from '../types/chat'
import { Sources } from './Sources'

type ChatMessageProps = {
  message: Message
}

export function ChatMessage({ message }: ChatMessageProps) {
  return (
    <div className={`message ${message.role}`}>
      {message.content ? (
        <p>
          {message.content}
          {message.isStreaming && (
            <span className="streaming-cursor">▍</span>
          )}
        </p>
      ) : message.isStreaming ? (
        <p>Antwort wird erstellt...</p>
      ) : null}

      {message.role === 'assistant' && (
        <Sources sources={message.sources ?? []} />
      )}
    </div>
  )
}
