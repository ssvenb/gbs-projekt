
import { useState, useRef, useEffect } from 'react'
import { ChatMessage } from './components/ChatMessage'
import { ChatInput } from './components/ChatInput'
import { ChatSettings } from './components/ChatSettings'
import { VisualizationPanel } from './components/visualizations/VisualizationPanel'
import type { Message } from './types/chat'
import type { SourceSelection } from './types/source'
import type { StreamEvent } from './types/stream'
import type { VisualizationView } from './types/view'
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

const BOTTOM_THRESHOLD_PX = 50

const TOKEN_USAGE_PREFERENCE_KEY = 'regesta-chatbot.show-token-usage'

function readTokenUsagePreference() {
  try {
    return window.localStorage.getItem(TOKEN_USAGE_PREFERENCE_KEY) === 'true'
  } catch {
    return false
  }
}

function App() {
  const [messages, setMessages] = useState<Message[]>(initialMessages)
  const [isLoading, setIsLoading] = useState(false)
  const [showTokenUsage, setShowTokenUsage] = useState(readTokenUsagePreference)
  const [activeView, setActiveView] = useState<VisualizationView>('map')
  const [sourceSelection, setSourceSelection] = useState<SourceSelection | null>(null)
  const [mapMessageId, setMapMessageId] = useState<string | null>(null)
  const [timelineMessageId, setTimelineMessageId] = useState<string | null>(null)
  const [isAtBottom, setIsAtBottom] = useState(true)

  const sourceMessage = sourceSelection
    ? messages.find((message) => message.id === sourceSelection.messageId)
    : messages.findLast((message) => message.sources?.length)

  const latestAssistantIndex = messages.findLastIndex((message) => message.role === 'assistant')
  const mapMessageIndex = mapMessageId
    ? messages.findIndex((message) => message.id === mapMessageId)
    : latestAssistantIndex
  const mapMessage = messages[mapMessageIndex]
  const mapQuestion = messages[mapMessageIndex - 1]

  const timelineMessageIndex = timelineMessageId
    ? messages.findIndex((message) => message.id === timelineMessageId)
    : latestAssistantIndex
  const timelineMessage = messages[timelineMessageIndex]
  const timelineQuestion = messages[timelineMessageIndex - 1]

  function selectSource(messageId: string, identifier: string) {
    setSourceSelection({ messageId, identifier })
    setActiveView('sources')
  }

  function changeTokenUsageVisibility(visible: boolean) {
    setShowTokenUsage(visible)
    try {
      window.localStorage.setItem(TOKEN_USAGE_PREFERENCE_KEY, String(visible))
    } catch {
      // Keep the preference in memory when storage is unavailable.
    }
  }

  const chatMessagesRef = useRef<HTMLElement | null>(null)
  const requestInProgress = useRef(false)
  const followLatest = useRef(true)
  const lastScrollTop = useRef(0)

  function scrollToEnd() {
    const chatMessages = chatMessagesRef.current
    chatMessages?.scrollTo({ top: chatMessages.scrollHeight, behavior: 'instant' })
  }

  function handleChatScroll() {
    const chatMessages = chatMessagesRef.current
    if (!chatMessages) return
    const { scrollTop } = chatMessages
    const distance = chatMessages.scrollHeight - scrollTop - chatMessages.clientHeight
    // Any upward movement stops following at once, otherwise the next streamed chunk
    // pulls a slow wheel or touch scroll back to the end before it leaves the threshold.
    if (scrollTop < lastScrollTop.current) {
      followLatest.current = false
    } else if (distance <= BOTTOM_THRESHOLD_PX) {
      followLatest.current = true
    }
    lastScrollTop.current = scrollTop
    setIsAtBottom(followLatest.current)
  }

  function jumpToEnd() {
    followLatest.current = true
    setIsAtBottom(true)
    scrollToEnd()
  }

  useEffect(() => {
    if (followLatest.current) scrollToEnd()
  }, [messages, isLoading])

  async function handleSend(question: string) {
    if (requestInProgress.current) return

    requestInProgress.current = true
    followLatest.current = true
    setIsAtBottom(true)
    setIsLoading(true)
    setMapMessageId(null)
    setTimelineMessageId(null)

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
                sources: event.data.sources,
              }

            case 'visualization':
              return {
                ...message,
                visualization: event.data.visualization,
              }

            case 'usage':
              return { ...message, usage: event.data }

            case 'error':
              return {
                ...message,
                completionStatus: 'failed',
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
                completionStatus: 'failed',
              }
            : message
        )
      )
    } finally {
      setMessages((prev) =>
        prev.map((message) =>
          message.id === assistantId
            ? { ...message, isStreaming: false, completionStatus: message.completionStatus ?? 'completed' }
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

      <main className="workspace">
        <section className="chat-container" aria-labelledby="chat-title">
          <header className="chat-header">
            <div>
              <h1 id="chat-title">Regesta Imperii</h1>
              <p>Historische Fragen anhand der Regesten erkunden</p>
            </div>
            <ChatSettings showTokenUsage={showTokenUsage} onShowTokenUsageChange={changeTokenUsageVisibility} />
          </header>

          <section className="chat-messages" ref={chatMessagesRef} onScroll={handleChatScroll}>
            {messages.map((message) => (
              <ChatMessage
                key={message.id}
                message={message}
                showTokenUsage={showTokenUsage}
                onSelectSource={(identifier) => selectSource(message.id, identifier)}
                onSelectMap={() => {
                  setMapMessageId(message.id)
                  setActiveView('map')
                }}
                onSelectTimeline={() => {
                  setTimelineMessageId(message.id)
                  setActiveView('timeline')
                }}
              />
            ))}
          </section>

          {!isAtBottom && (
            <button type="button" className="chat-scroll-end" onClick={jumpToEnd}>
              Zum Ende
            </button>
          )}

          <ChatInput onSend={handleSend} disabled={isLoading} />
        </section>

        <VisualizationPanel
          activeView={activeView}
          onViewChange={setActiveView}
          sources={sourceMessage?.sources ?? []}
          sourceMessageId={sourceMessage?.id}
          sourceSelection={sourceSelection}
          mapData={mapMessage?.visualization?.map ?? []}
          mapMessageId={mapMessage?.id}
          mapQuestion={mapQuestion?.role === 'user' ? mapQuestion.content : undefined}
          mapPending={mapMessage?.isStreaming ?? false}
          timelineData={timelineMessage?.visualization?.timeline ?? []}
          timelineMessageId={timelineMessage?.id}
          timelineQuestion={timelineQuestion?.role === 'user' ? timelineQuestion.content : undefined}
          timelinePending={timelineMessage?.isStreaming ?? false}
        />
      </main>
    </div>
  )
}

export default App
