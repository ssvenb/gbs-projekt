
import { useState, useRef, useEffect } from 'react'
import { ChatMessage } from './components/ChatMessage'
import { ChatInput } from './components/ChatInput'
import { ExampleQuestions } from './components/ExampleQuestions'
import { ChatManagement } from './components/ChatManagement'
import { ResizableWorkspace } from './components/ResizableWorkspace'
import { TransparencyNotice } from './components/TransparencyNotice'
import { ChatSettings } from './components/ChatSettings'
import { VisualizationPanel } from './components/visualizations/VisualizationPanel'
import type { ChatSession, Message } from './types/chat'
import type { SourceSelection } from './types/source'
import type { StreamEvent } from './types/stream'
import type { VisualizationView } from './types/view'
import { streamChatMessage } from './services/chatApi'
import { friendlyRequestError, friendlyStreamError } from './services/chatErrors'
import { restoreChats } from './services/chatStorage'
import { useChatPersistence } from './services/useChatPersistence'
import { automaticChatTitle, normalizeChatTitle } from './services/chatTitles'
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
const AGENT_ACTIVITY_PREFERENCE_KEY = 'regesta-chatbot.show-agent-activity'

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
  const [exportError, setExportError] = useState('')
  const activeChat = chats.find((chat) => chat.id === selectedId) ?? chats[0]
  useChatPersistence({ version: 1, chats, activeId: activeChat.id }, restored.disabled, setStorageWarning)
  const { messages, isLoading } = activeChat
  const [showTokenUsage, setShowTokenUsage] = useState(readTokenUsagePreference)
  const [showAgentActivity, setShowAgentActivity] = useState(() => {
    try { return window.localStorage.getItem(AGENT_ACTIVITY_PREFERENCE_KEY) !== 'false' }
    catch { return true }
  })
  const [activeModel, setActiveModel] = useState<string | null>(null)
  const [activeView, setActiveView] = useState<VisualizationView>('map')
  const [sourceSelection, setSourceSelection] = useState<SourceSelection | null>(null)
  const [networkSelection, setNetworkSelection] = useState<{ messageId: string; uuid: string; resultIndex: number } | null>(null)
  const [mapMessageId, setMapMessageId] = useState<string | null>(null)
  const [timelineMessageId, setTimelineMessageId] = useState<string | null>(null)
  const [isAtBottom, setIsAtBottom] = useState(true)

  useEffect(() => {
    const controller = new AbortController()
    async function loadModel() {
      try {
        const response = await fetch('/api/model', { signal: controller.signal })
        if (!response.ok) return
        const data: unknown = await response.json()
        if (data && typeof data === 'object' && 'model' in data &&
            typeof data.model === 'string' && data.model.trim()) {
          setActiveModel(data.model)
        }
      } catch {
        // The chat remains usable when model information is unavailable.
      }
    }
    void loadModel()
    return () => controller.abort()
  }, [])

  const sourceMessage = sourceSelection
    ? messages.find((message) => message.id === sourceSelection.messageId)
    : messages.findLast((message) => message.sources?.length)

  const latestAssistantIndex = messages.findLastIndex((message) => message.role === 'assistant')
  const latestAssistant = messages[latestAssistantIndex]
  const networkData = latestAssistant?.visualization?.network ?? []
  const selectedPerson = networkSelection?.messageId === latestAssistant?.id
    ? networkData[networkSelection.resultIndex]?.nodes.find((node) => node.uuid === networkSelection.uuid) ?? null
    : null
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

  function selectNetworkPerson(uuid: string, resultIndex: number) {
    if (!latestAssistant) return
    setNetworkSelection({ messageId: latestAssistant.id, uuid, resultIndex })
    setActiveView('profile')
  }

  function changeTokenUsageVisibility(visible: boolean) {
    setShowTokenUsage(visible)
    try {
      window.localStorage.setItem(TOKEN_USAGE_PREFERENCE_KEY, String(visible))
    } catch {
      // Keep the preference in memory when storage is unavailable.
    }
  }

  function changeAgentActivityVisibility(visible: boolean) {
    setShowAgentActivity(visible)
    try { window.localStorage.setItem(AGENT_ACTIVITY_PREFERENCE_KEY, String(visible)) }
    catch { /* Keep the setting in memory when storage is unavailable. */ }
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
    setNetworkSelection(null)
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

  function renameChat(id: string, title: string) {
    setChats((previous) => previous.map((chat) => chat.id === id
      ? { ...chat, title, titleOrigin: 'manual', updatedAt: new Date().toISOString() } : chat))
  }

  function downloadChat(chat: ChatSession) {
    try { exportChat(chat); setExportError('') }
    catch { setExportError('Der Chat konnte nicht exportiert werden. Bitte versuche es erneut.') }
  }

  function deleteChat(id: string) {
    const chat = chats.find((item) => item.id === id)
    if (!chat) return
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
    setNetworkSelection(null)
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
      if (event.event === 'error') console.error('Chat stream reported an error:', event.data)
      setMessages((prev) =>
        prev.map((message) => {
          if (message.id !== assistantId) {
            return message
          }

          switch (event.event) {
            case 'round_start':
              if (!Number.isSafeInteger(event.data.round) || event.data.round < 1) return message
              return { ...message, steps: [...(message.steps ?? []),
                { round: event.data.round, reasoning: '', activities: [] }] }

            case 'reasoning_delta':
              return {
                ...message,
                reasoning:
                  (message.reasoning ?? '') + event.data.text,
                steps: (message.steps?.length ? message.steps : [{ round: 1, reasoning: '', activities: [] }])
                  .map((step, index, steps) => index === steps.length - 1
                    ? { ...step, reasoning: step.reasoning + event.data.text } : step),
              }

            case 'answer_delta':
              return {
                ...message,
                content: message.content + event.data.text,
              }

            case 'tool_start':
              {
              const activity = {
                id: event.data.id, toolName: event.data.name, arguments: event.data.arguments,
                status: 'running' as const,
              }
              return {
                ...message,
                activities: [...(message.activities ?? []), activity],
                steps: (message.steps?.length ? message.steps : [{ round: 1, reasoning: '', activities: [] }])
                  .map((step, index, steps) => index === steps.length - 1
                    ? { ...step, activities: [...step.activities, activity] } : step),
              }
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
                          summary: event.data.summary,
                        }
                      : activity
                ),
                steps: message.steps?.map((step) => ({ ...step, activities: step.activities.map((activity) =>
                  activity.id === event.data.id ? { ...activity, status: event.data.status, summary: event.data.summary } : activity) })),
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

            case 'metadata':
              return { ...message, model: event.data.model, durationSeconds: event.data.duration_seconds }

            case 'usage':
              return { ...message, usage: event.data }

            case 'error':
              return {
                ...message,
                completionStatus: 'failed',
                content: message.content
                  ? `${message.content}\n\n${friendlyStreamError(event.data.message)}`
                  : friendlyStreamError(event.data.message),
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
                  ? `${message.content}\n\n${friendlyRequestError(error)}`
                  : friendlyRequestError(error),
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
      <ChatManagement chats={chats} activeId={activeChat.id} exportError={exportError}
        onNew={newChat} onSelect={selectChat} onRename={renameChat} onDelete={deleteChat} onExport={downloadChat} />

      <ResizableWorkspace>
        <section className="chat-container" aria-labelledby="chat-title">
          <header className="chat-header">
            <div>
              <h1 id="chat-title">Regesta Imperii</h1>
              <p>Historische Fragen anhand der Regesten erkunden</p>
              <p className="active-model">Aktives Modell: {activeModel ?? 'nicht verfügbar'}</p>
            </div>
            <ChatSettings showTokenUsage={showTokenUsage} onShowTokenUsageChange={changeTokenUsageVisibility}
              showAgentActivity={showAgentActivity} onShowAgentActivityChange={changeAgentActivityVisibility} />
          </header>

          <TransparencyNotice model={activeModel} />

          {storageWarning && <p role="status" className="storage-warning">{storageWarning}</p>}

          <section className="chat-messages" ref={chatMessagesRef} onScroll={handleChatScroll}>
            {messages.map((message) => (
              <ChatMessage
                key={message.id}
                message={message}
                showTokenUsage={showTokenUsage}
                showAgentActivity={showAgentActivity}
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
            {!messages.some((message) => message.role === 'user') &&
              <ExampleQuestions onSelect={handleSend} disabled={isLoading} />}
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
          profileData={selectedPerson ? [] : messages[latestAssistantIndex]?.visualization?.profile ?? []}
          profileSources={messages[latestAssistantIndex]?.sources ?? []}
          selectedPerson={selectedPerson}
          networkData={networkData}
          networkMessageId={latestAssistant?.id}
          networkQuestion={messages[latestAssistantIndex - 1]?.role === 'user'
            ? messages[latestAssistantIndex - 1].content : undefined}
          networkPending={latestAssistant?.isStreaming ?? false}
          onSelectPerson={selectNetworkPerson}
        />
      </ResizableWorkspace>
    </div>
  )
}

export default App
