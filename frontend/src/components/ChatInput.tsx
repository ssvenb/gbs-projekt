import { useState, type SubmitEvent } from 'react'

type ChatInputProps = {
    onSend: (message: string) => void
    disabled?: boolean
}

export function ChatInput({
    onSend,
    disabled = false
}: ChatInputProps) {
    const [input, setInput] = useState('')

    function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
        event.preventDefault()

        const message = input.trim()

        if (!message || disabled) return

        onSend(message)
        setInput('')
    }

    return (
        <form className="chat-input" onSubmit={handleSubmit}>
            <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Stelle eine Frage zu den Regesta Imperii ..."
                disabled={disabled}
            />
            <button type="submit" disabled={!input.trim() || disabled}>
                Senden
            </button>
        </form>
    )
}