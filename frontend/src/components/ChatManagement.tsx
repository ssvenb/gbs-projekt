import { useEffect, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import type { ChatSession } from '../types/chat'
import { MAX_CHAT_TITLE_LENGTH, normalizeChatTitle } from '../services/chatTitles'

const SIDEBAR_KEY = 'regesta-chatbot.sidebar-collapsed'

function readSidebarCollapsed() {
  try { return window.localStorage.getItem(SIDEBAR_KEY) === 'true' }
  catch { return false }
}

function ChatDialog({ title, description, children, initialFocus, onCancel, restoreFocus }: {
  title: string; description?: string; children: ReactNode; initialFocus: string
  onCancel: () => void; restoreFocus: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const restore = useRef(restoreFocus)
  useEffect(() => {
    const node = dialog.current!
    const returnFocus = restore.current
    node.showModal()
    node.querySelector<HTMLElement>(initialFocus)?.focus()
    return () => { node.close(); returnFocus() }
  }, [initialFocus])
  return createPortal(
    <dialog ref={dialog} className="chat-dialog" aria-labelledby="chat-dialog-title"
      aria-describedby={description ? 'chat-dialog-description' : undefined}
      onCancel={(event) => { event.preventDefault(); onCancel() }}
      onKeyDown={(event) => {
        if (event.key === 'Escape') { event.preventDefault(); onCancel() }
        if (event.key === 'Tab') {
          const controls = Array.from(dialog.current!.querySelectorAll<HTMLElement>('input, button'))
          const first = controls[0], last = controls.at(-1)
          if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus() }
          else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus() }
        }
      }}>
      <h2 id="chat-dialog-title">{title}</h2>
      {description && <p id="chat-dialog-description">{description}</p>}
      {children}
    </dialog>, document.body,
  )
}

type Props = {
  chats: ChatSession[]; activeId: string; exportError: string
  onNew: () => void; onSelect: (id: string) => void
  onRename: (id: string, title: string) => void
  onDelete: (id: string) => void; onExport: (chat: ChatSession) => void
}

export function ChatManagement({ chats, activeId, exportError, onNew, onSelect, onRename, onDelete, onExport }: Props) {
  const [collapsed, setCollapsed] = useState(readSidebarCollapsed)
  const [menu, setMenu] = useState<{ id: string; top: number; left: number } | null>(null)
  const [dialog, setDialog] = useState<{ kind: 'rename' | 'delete'; chat: ChatSession } | null>(null)
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const menuRef = useRef<HTMLDivElement>(null)
  const origin = useRef<HTMLButtonElement | null>(null)
  const sidebar = useRef<HTMLElement>(null)

  function restoreFocus() {
    // Deletion can remove the initiating row; wait for React to commit its replacement.
    setTimeout(() => {
      if (origin.current?.isConnected) origin.current.focus()
      else (sidebar.current?.querySelector<HTMLElement>('[aria-current="page"]') ?? sidebar.current?.querySelector<HTMLElement>('.new-chat-button'))?.focus()
    }, 0)
  }

  useEffect(() => {
    if (!menu) return
    menuRef.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus()
    const dismiss = (event: PointerEvent) => {
      if (!menuRef.current?.contains(event.target as Node) && !origin.current?.contains(event.target as Node)) setMenu(null)
    }
    const close = () => setMenu(null)
    document.addEventListener('pointerdown', dismiss)
    window.addEventListener('resize', close)
    window.addEventListener('scroll', close, true)
    return () => {
      document.removeEventListener('pointerdown', dismiss)
      window.removeEventListener('resize', close)
      window.removeEventListener('scroll', close, true)
    }
  }, [menu])

  function openDialog(kind: 'rename' | 'delete', chat: ChatSession) {
    setMenu(null)
    setDraft(chat.title)
    setError('')
    setDialog({ kind, chat })
  }
  const menuChat = chats.find((chat) => chat.id === menu?.id)

  function toggleSidebar() {
    setMenu(null)
    setCollapsed((current) => {
      const next = !current
      try { window.localStorage.setItem(SIDEBAR_KEY, String(next)) }
      catch { /* Keep the current layout when storage is unavailable. */ }
      return next
    })
  }

  return (
    <aside ref={sidebar} className={`sidebar${collapsed ? ' sidebar-collapsed' : ''}`}>
      <div className="sidebar-header">
        <h2>Regesta Chatbot</h2>
        <button type="button" className="sidebar-toggle" aria-label={collapsed ? 'Chatverlauf ausklappen' : 'Chatverlauf einklappen'}
          title={collapsed ? 'Chatverlauf ausklappen' : 'Chatverlauf einklappen'} aria-expanded={!collapsed}
          onClick={toggleSidebar}><span aria-hidden="true">{collapsed ? '»' : '«'}</span></button>
      </div>
      <button type="button" className="new-chat-button" title="Neuer Chat" aria-label="Neuer Chat"
        onClick={() => { setMenu(null); onNew() }}><span aria-hidden="true">＋</span><span className="sidebar-button-text">Neuer Chat</span></button>
      <nav aria-label="Chats" className="chat-list">
        {chats.map((chat) => (
          <div key={chat.id} className={`chat-list-row${chat.id === activeId ? ' active' : ''}`}>
            <button type="button" className="chat-select" title={chat.title} aria-label={collapsed ? chat.title : undefined}
              aria-current={chat.id === activeId ? 'page' : undefined} onClick={() => { setMenu(null); onSelect(chat.id) }}>
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7"><path d="M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 3v-3H3V6a2 2 0 0 1 2-2Z" /></svg>
              <span className="chat-row-title">{chat.title}{chat.isLoading ? ' …' : ''}</span>
            </button>
            <button type="button" className="chat-menu-trigger" title={`Chat-Aktionen: ${chat.title}`} aria-label={`Chat-Aktionen: ${chat.title}`}
              aria-haspopup="menu" aria-expanded={menu?.id === chat.id} aria-controls={menu?.id === chat.id ? 'chat-actions-menu' : undefined}
              onClick={(event) => {
                origin.current = event.currentTarget
                if (menu?.id === chat.id) { setMenu(null); return }
                const rect = event.currentTarget.getBoundingClientRect()
                setMenu({ id: chat.id, left: Math.max(8, Math.min(rect.right - 192, window.innerWidth - 200)),
                  top: Math.max(8, Math.min(rect.bottom + 4, window.innerHeight - 156)) })
              }}><span aria-hidden="true">⋯</span></button>
          </div>
        ))}
      </nav>
      {exportError && <p role="status">{exportError}</p>}
      {menu && menuChat && createPortal(
        <div ref={menuRef} id="chat-actions-menu" role="menu" aria-label={`Aktionen für ${menuChat.title}`}
          className="chat-action-menu" style={{ top: menu.top, left: menu.left }}
          onKeyDown={(event) => {
            const items = Array.from(menuRef.current!.querySelectorAll<HTMLButtonElement>('[role="menuitem"]'))
            const index = items.indexOf(document.activeElement as HTMLButtonElement)
            if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
              event.preventDefault()
              const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1 : (index + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length
              items[next].focus()
            }
            if (event.key === 'Escape') { event.preventDefault(); setMenu(null); origin.current?.focus() }
            if (event.key === 'Tab') { setMenu(null); origin.current?.focus() }
          }}>
          <button type="button" role="menuitem" onClick={() => openDialog('rename', menuChat)}>Umbenennen</button>
          <button type="button" role="menuitem" onClick={() => { setMenu(null); onExport(menuChat); origin.current?.focus() }}>JSON exportieren</button>
          <button type="button" role="menuitem" className="danger" onClick={() => openDialog('delete', menuChat)}>Löschen</button>
        </div>, document.body,
      )}
      {dialog && <ChatDialog title={dialog.kind === 'rename' ? 'Chat umbenennen' : 'Chat löschen?'}
        description={dialog.kind === 'delete' ? `„${dialog.chat.title}“ wird gelöscht. Diese Aktion kann nicht rückgängig gemacht werden.` : undefined}
        initialFocus={dialog.kind === 'rename' ? 'input' : '[data-cancel]'} onCancel={() => setDialog(null)} restoreFocus={restoreFocus}>
        {dialog.kind === 'rename' ? (
          <form onSubmit={(event) => {
            event.preventDefault()
            const title = normalizeChatTitle(draft)
            if (!title) { setError('Bitte gib einen Titel ein.'); return }
            onRename(dialog.chat.id, title); setDialog(null)
          }}>
            <label htmlFor="chat-title-input">Chat-Titel</label>
            <input id="chat-title-input" value={draft} maxLength={MAX_CHAT_TITLE_LENGTH}
              aria-invalid={Boolean(error)} aria-describedby={error ? 'chat-title-error' : undefined}
              onChange={(event) => { setDraft(event.target.value); setError('') }} />
            {error && <p id="chat-title-error" role="alert" className="dialog-error">{error}</p>}
            <div className="dialog-actions"><button type="button" onClick={() => setDialog(null)}>Abbrechen</button><button type="submit" className="primary">Speichern</button></div>
          </form>
        ) : <div className="dialog-actions"><button type="button" data-cancel onClick={() => setDialog(null)}>Abbrechen</button><button type="button" className="destructive" onClick={() => { onDelete(dialog.chat.id); setDialog(null) }}>Löschen</button></div>}
      </ChatDialog>}
    </aside>
  )
}
