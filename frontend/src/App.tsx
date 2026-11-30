
import { useState, useRef, useEffect } from 'react'
import { ChatMessage } from './components/ChatMessage'
import { ChatInput } from './components/ChatInput'
import type { Message } from './types/chat'
import type { StreamEvent } from './types/stream'
import { streamChatMessage } from './services/chatApi'
import './App.css'

const initialMessages: Message[] = [
  {
    id: 'welcome',
    role: 'assistant',
    content:
      'Willkommen beim Regesta Chatbot! Stelle eine Frage zu Friedrich III. und den Regesta Imperii.',
  },
]

function App() {
  const [messages, setMessages] = useState<Message[]>(initialMessages)
  const [isLoading, setIsLoading] = useState(false)

  const messagesEndRef = useRef<HTMLDivElement | null>(null)
  const requestInProgress = useRef(false)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: 'instant',
      block: 'end',
    })
  }, [messages, isLoading])

  async function handleSend(question: string) {
    if (requestInProgress.current) return

    requestInProgress.current = true
    setIsLoading(true)

    const assistantId = crypto.randomUUID()

    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: 'user',
      content: question,
    }

    const assistantMessage: Message = {
      id: assistantId,
      role: 'assistant',
      content: '',
      reasoning: '',
      activities: [],
      sources: [],
      visualization: null,
      isStreaming: true,
    }

    setMessages((prev) => [
      ...prev,
      userMessage,
      assistantMessage,
    ])

    function handleEvent(event: StreamEvent) {
      setMessages((prev) =>
        prev.map((message) => {
          if (message.id !== assistantId) {
            return message
          }

          switch (event.event) {
            case 'reasoning_delta':
              return {
                ...message,
                reasoning:
                  (message.reasoning ?? '') + event.data.text,
              }

            case 'answer_delta':
              return {
                ...message,
                content: message.content + event.data.text,
              }

            case 'tool_start':
              return {
                ...message,
                activities: [
                  ...(message.activities ?? []),
                  {
                    id: event.data.id,
                    toolName: event.data.name,
                    status: 'running' as const,
                  },
                ],
              }

            case 'tool_end':
              return {
                ...message,
                activities: (message.activities ?? []).map(
                  (activity) =>
                    activity.id === event.data.id
                      ? {
                          ...activity,
                          status: event.data.status,
                        }
                      : activity
                ),
              }

            case 'sources':
              return {
                ...message,
                sources: event.data.sources.map((url) => ({
                  title: url,
                  url,
                })),
              }

            case 'visualization':
              return {
                ...message,
                visualization: event.data.visualization,
              }

            case 'error':
              return {
                ...message,
                content: message.content
                  ? `${message.content}\n\n${event.data.message}`
                  : event.data.message,
              }

            case 'done':
              return {
                ...message,
                isStreaming: false,
              }

            default:
              return message
          }
        })
      )
    }

    try {
      await streamChatMessage(question, handleEvent)
    } catch (error) {
      console.error('Streaming request failed:', error)

      setMessages((prev) =>
        prev.map((message) =>
          message.id === assistantId
            ? {
                ...message,
                content: message.content
                  ? `${message.content}\n\nDie Verbindung wurde unterbrochen.`
                  : 'Die Anfrage konnte nicht verarbeitet werden. Bitte versuche es erneut.',
                isStreaming: false,
              }
            : message
        )
      )
    } finally {
      setMessages((prev) =>
        prev.map((message) =>
          message.id === assistantId
            ? { ...message, isStreaming: false }
            : message
        )
      )

      requestInProgress.current = false
      setIsLoading(false)
    }
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <h2>Regesta Chatbot</h2>

        <nav>
          <button type="button" className="nav-item active">
            Chat
          </button>
        </nav>
      </aside>

      <main className="chat-container">
        <header className="chat-header">
          <h1>Regesta Imperii</h1>
          <p>Historische Fragen anhand der Regesten erkunden</p>
        </header>

        <section className="chat-messages">
          {messages.map((message) => (
            <ChatMessage key={message.id} message={message} />
          ))}

          <div ref={messagesEndRef} />
        </section>

        <ChatInput
          onSend={handleSend}
          disabled={isLoading}
        />
      </main>
    </div>
  )
}

export default App
