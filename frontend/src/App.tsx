import { useState, useRef, useEffect } from 'react'
import {ChatMessage} from './components/ChatMessage'
import {ChatInput} from './components/ChatInput'
import type { Message } from './types/chat'
import './App.css'
import { sendChatMessage } from './services/chatApi'

const initialMessages: Message[] = [
  {
    id:"welcome",
    role: 'assistant',
    content: 'Willkommen beim Regesta Chatbot! Stelle eine Frage zu Friedrich III. und den Regesta Imperii.',
  }
]

function App() {
  const [messages, setMessages] = useState<Message[]>(initialMessages)
  const [isLoading, setIsLoading] = useState(false)

  const messagesEndRef = useRef<HTMLDivElement | null>(null)
  
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ 
      behavior: 'smooth',
      block: 'end',})
  }, [messages, isLoading])

  async function handleSend(question: string) {
    if (isLoading) return

    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: 'user',
      content: question
    }

    setMessages(prevMessages => [
      ...prevMessages, 
      userMessage, 
      ])
    setIsLoading(true)

    try {
      const response = await sendChatMessage(question)
      const assistantMessage: Message = {
        id: crypto.randomUUID(),
        role: 'assistant',
        content: response.answer,
        sources: response.sources.map((url) => ({
          title: url, // Assuming the title is the same as the URL for now
          url: url
        }))
      }

      setMessages(prevMessages => [
        ...prevMessages, 
        assistantMessage, 
      ])
    } catch (error) {
     console.error('Failed to send chat message:', error)

     const errorMessage: Message = {
        id: crypto.randomUUID(),
        role: 'assistant',
        content: 'Die Anfrage konnte nicht verarbeitet werden. Bitte versuche es erneut.'
      }
      setMessages(prevMessages => [
        ...prevMessages, 
        errorMessage, 
      ])
    } finally {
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
          {messages.map(message => (
            <ChatMessage key={message.id} message={message} />
          ))}

          {isLoading && (
          <div className="loading-indicator">
            <p>Der Chatbot denkt nach...</p>
          </div>
        )}

        <div ref={messagesEndRef} />
        </section>

        <ChatInput onSend={handleSend} disabled={isLoading} />
      </main>
    </div>
  )
}

export default App