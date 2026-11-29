import type { Message } from "../types/chat"
import { Sources } from "./Sources"

type ChatMessageProps = {
    message: Message
}

export function ChatMessage({ message }: ChatMessageProps) {
    return (
        <div className={`message ${message.role}`}>
            <p>{message.content}</p>
            {message.role === 'assistant' && (
                <Sources sources={message.sources ?? []} />
            )}
        </div>
    )
}