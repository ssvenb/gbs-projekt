
import { useState, useRef, useEffect } from 'react'
import { ChatMessage } from './components/ChatMessage'
import { ChatInput } from './components/ChatInput'
import { ChatSettings } from './components/ChatSettings'
import { VisualizationPanel } from './components/visualizations/VisualizationPanel'
import type { ChatSession, Message } from './types/chat'
import type { SourceSelection } from './types/source'
import type { StreamEvent } from './types/stream'
import type { VisualizationView } from './types/view'
import { streamChatMessage } from './services/chatApi'
import { restoreChats } from './services/chatStorage'
import { useChatPersistence } from './services/useChatPersistence'
import { automaticChatTitle, normalizeChatTitle, MAX_CHAT_TITLE_LENGTH } from './services/chatTitles'
import { exportChat } from './services/chatExport'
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

function createChat(): ChatSession {
  const now = new Date().toISOString()
  return { id: crypto.randomUUID(), sessionId: crypto.randomUUID(), title: 'Neuer Chat', titleOrigin: 'provisional',
    createdAt: now, updatedAt: now, messages: [...initialMessages], isLoading: false }
}

function App() {
  const [restored] = useState(restoreChats)
  const [chats, setChats] = useState<ChatSession[]>(() => restored.snapshot?.chats ?? [createChat()])
  const [selectedId, setSelectedId] = useState<string | null>(restored.snapshot?.activeId ?? null)
  const [storageWarning, setStorageWarning] = useState(restored.warning)
  const [renamingId, setRenamingId] = useState<string | null>(null)
  const [titleDraft, setTitleDraft] = useState('')
  const [titleError, setTitleError] = useState('')
  const [exportError, setExportError] = useState('')
  const activeChat = chats.find((chat) => chat.id === selectedId) ?? chats[0]
  useChatPersistence({ version: 1, chats, activeId: activeChat.id }, restored.disabled, setStorageWarning)
  const { messages, isLoading } = activeChat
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
  const requestInProgress = useRef(new Set<string>())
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

  function selectChat(id: string) {
    setSelectedId(id)
    setSourceSelection(null)
    setMapMessageId(null)
    setTimelineMessageId(null)
    setActiveView('map')
    followLatest.current = true
    lastScrollTop.current = 0
    setIsAtBottom(true)
  }

  function newChat() {
    const chat = createChat()
    setChats((previous) => [...previous, chat])
    selectChat(chat.id)
  }

  function renameChat(id: string) {
    const title = normalizeChatTitle(titleDraft)
    if (!title) { setTitleError('Bitte gib einen Titel ein.'); return }
    setChats((previous) => previous.map((chat) => chat.id === id
      ? { ...chat, title, titleOrigin: 'manual', updatedAt: new Date().toISOString() } : chat))
    setRenamingId(null)
    setTitleError('')
  }

  function downloadChat(chat: ChatSession) {
    try { exportChat(chat); setExportError('') }
    catch { setExportError('Der Chat konnte nicht exportiert werden. Bitte versuche es erneut.') }
  }

  function deleteChat(id: string) {
    const chat = chats.find((item) => item.id === id)
    if (!chat || !window.confirm(`Chat „${chat.title}“ wirklich löschen?`)) return
    const remaining = chats.filter((item) => item.id !== id)
    if (!remaining.length) remaining.push(createChat())
    setChats(remaining)
    if (activeChat.id === id) selectChat(remaining[0].id)
    // In-flight callbacks only map existing IDs; a deleted chat can never be reinserted.
  }

  async function handleSend(question: string) {
    const chatId = activeChat.id
    if (requestInProgress.current.has(chatId)) return
    requestInProgress.current.add(chatId)
    // Capture the originating chat for every event and finalizer, even after switching.
    function setMessages(update: (previous: Message[]) => Message[]) {
      setChats((previous) => previous.map((chat) => chat.id === chatId
        ? { ...chat, messages: update(chat.messages), updatedAt: new Date().toISOString() } : chat))
    }
    function setIsLoading(loading: boolean) {
      setChats((previous) => previous.map((chat) => chat.id === chatId
        ? { ...chat, isLoading: loading } : chat))
    }
    setChats((previous) => previous.map((chat) => chat.id === chatId && chat.titleOrigin !== 'manual' && !chat.messages.some((message) => message.role === 'user')
      ? { ...chat, title: normalizeChatTitle(question) || 'Neuer Chat' } : chat))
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
      await streamChatMessage(question, activeChat.sessionId, handleEvent)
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

      setChats((previous) => previous.map((chat) => {
        if (chat.id !== chatId || chat.titleOrigin === 'manual' || chat.titleOrigin === 'automatic') return chat
        const firstSuccess = chat.messages.find((message) => message.role === 'assistant' && message.completionStatus === 'completed')
        if (firstSuccess?.id !== assistantId) return chat
        return { ...chat, title: automaticChatTitle(chat.messages.find((message) => message.role === 'user')?.content ?? ''), titleOrigin: 'automatic' }
      }))
      requestInProgress.current.delete(chatId)
      setIsLoading(false)
    }
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <h2>Regesta Chatbot</h2>

        <button type="button" className="nav-item" onClick={newChat}>Neuer Chat</button>
        <nav aria-label="Chats">
          {chats.map((chat) => (
            <div key={chat.id} className="chat-list-entry">
            <div className="chat-list-row">
            <button type="button" className={`nav-item${chat.id === activeChat.id ? ' active' : ''}`}
              aria-current={chat.id === activeChat.id ? 'page' : undefined}
              onClick={() => selectChat(chat.id)}>
              {chat.title}{chat.isLoading ? ' …' : ''}
            </button>
            <button type="button" className="nav-item chat-delete" aria-label={`Chat löschen: ${chat.title}`}
              onClick={() => deleteChat(chat.id)}>Löschen</button>
            </div>
            <div className="chat-list-row">
              <button type="button" className="nav-item chat-delete" aria-label={`Chat umbenennen: ${chat.title}`}
                onClick={() => { setRenamingId(chat.id); setTitleDraft(chat.title); setTitleError('') }}>Umbenennen</button>
              <button type="button" className="nav-item chat-delete" aria-label={`Chat exportieren: ${chat.title}`}
                onClick={() => downloadChat(chat)}>JSON exportieren</button>
            </div>
            {renamingId === chat.id && (
              <form className="chat-rename" onSubmit={(event) => { event.preventDefault(); renameChat(chat.id) }}
                onKeyDown={(event) => { if (event.key === 'Escape') setRenamingId(null) }}>
                <label htmlFor={`title-${chat.id}`}>Chat-Titel</label>
                <input autoFocus id={`title-${chat.id}`} value={titleDraft} maxLength={MAX_CHAT_TITLE_LENGTH}
                  aria-invalid={Boolean(titleError)} aria-describedby={titleError ? 'title-error' : undefined}
                  onChange={(event) => { setTitleDraft(event.target.value); setTitleError('') }} />
                {titleError && <p id="title-error" role="alert">{titleError}</p>}
                <button type="submit">Speichern</button>
                <button type="button" onClick={() => setRenamingId(null)}>Abbrechen</button>
              </form>
            )}
            </div>
          ))}
        </nav>
        {exportError && <p role="status">{exportError}</p>}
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

          {storageWarning && <p role="status" className="storage-warning">{storageWarning}</p>}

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

          <ChatInput key={activeChat.id} onSend={handleSend} disabled={isLoading} />
        </section>

        <VisualizationPanel
          key={activeChat.id}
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
