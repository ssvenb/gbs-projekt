import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { ChatSession } from '../types/chat'
import { ChatManagement } from './ChatManagement'

const chat: ChatSession = {
  id: 'one', sessionId: 'session-one', title: 'Erster Chat', titleOrigin: 'manual',
  createdAt: '2027-01-01T00:00:00Z', updatedAt: '2027-01-01T00:00:00Z', messages: [], isLoading: false,
}

const onNew = vi.fn()
const onSelect = vi.fn()
const onRename = vi.fn()
const onDelete = vi.fn()
const onExport = vi.fn()

function showSidebar() {
  return render(<ChatManagement chats={[chat]} activeId={chat.id} exportError="" onNew={onNew} onSelect={onSelect}
    onRename={onRename} onDelete={onDelete} onExport={onExport} />)
}

beforeEach(() => {
  const values = new Map<string, string>()
  vi.stubGlobal('localStorage', {
    getItem: vi.fn((key: string) => values.get(key) ?? null),
    setItem: vi.fn((key: string, value: string) => values.set(key, value)),
  })
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.clearAllMocks()
})

it('keeps new chat, selection and history actions usable in the collapsed rail', () => {
  const view = showSidebar()
  fireEvent.click(screen.getByRole('button', { name: 'Chatverlauf einklappen' }))
  const sidebar = screen.getByRole('complementary')
  expect(sidebar.classList.contains('sidebar-collapsed')).toBe(true)
  expect(localStorage.getItem('regesta-chatbot.sidebar-collapsed')).toBe('true')
  fireEvent.click(screen.getByRole('button', { name: 'Neuer Chat' }))
  fireEvent.click(screen.getByRole('button', { name: 'Erster Chat' }))
  expect(onNew).toHaveBeenCalledOnce()
  expect(onSelect).toHaveBeenCalledWith('one')
  fireEvent.click(screen.getByRole('button', { name: 'Chat-Aktionen: Erster Chat' }))
  expect(screen.getByRole('menuitem', { name: 'Umbenennen' })).toBeTruthy()
  expect(screen.getByRole('menuitem', { name: 'JSON exportieren' })).toBeTruthy()
  fireEvent.click(screen.getByRole('menuitem', { name: 'JSON exportieren' }))
  expect(onExport).toHaveBeenCalledWith(chat)
  view.unmount()
  showSidebar()
  expect(screen.getByRole('complementary').classList.contains('sidebar-collapsed')).toBe(true)
  fireEvent.click(screen.getByRole('button', { name: 'Chatverlauf ausklappen' }))
  expect(localStorage.getItem('regesta-chatbot.sidebar-collapsed')).toBe('false')
})
