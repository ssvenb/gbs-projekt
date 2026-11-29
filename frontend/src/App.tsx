import { useState, type SubmitEvent } from 'react'
import './App.css'

type Message = {
  id: string,
  role: 'user' | 'assistant',
  content: string
}

const initialMessages: Message[] = [
  {
    id:"welcome",
    role: 'assistant',
    content: 'Willkommen beim Regesta Chatbot! Stelle eine Frage zu Friedrich III. und den Regesta Imperii.'
  }
]

function App() {
  const [messages, setMessages] = useState<Message[]>(initialMessages)
  const [input, setInput] = useState('')

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()

    const question = input.trim()

    if (!question) return

    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: 'user',
      content: question
    }

    const assistantMessage: Message = {
      id: crypto.randomUUID(),
      role: 'assistant',
      content: 'Testantwort vom Regesta Chatbot: ' + question
    }

    setMessages(prev => [...prev, userMessage, assistantMessage])
    setInput('')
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
            <div key={message.id} className={`message ${message.role}`}>
              <p>{message.content}</p>
            </div>
          ))}
        </section>

        <form className="chat-input" onSubmit={handleSubmit}>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Stelle eine Frage zu den Regesta Imperii ..."
          />
          <button type="submit" disabled={!input.trim()}>Senden</button>
        </form>
      </main>
    </div>
  )
}

export default App