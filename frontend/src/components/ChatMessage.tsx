import type { Message } from "../types/chat"

type ChatMessageProps = {
    message: Message
}

export function ChatMessage({ message }: ChatMessageProps) {
    return (
        <div className={`message ${message.role}`}>
            <p>{message.content}</p>
        </div>
    )
}