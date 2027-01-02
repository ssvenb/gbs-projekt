import { afterEach, expect, it, vi } from 'vitest'
import { wikidataProfile } from '../test/profileFixture'
import { personNetwork } from '../test/networkFixture'
import { CHAT_STORAGE_KEY, restoreChats } from './chatStorage'

afterEach(() => vi.unstubAllGlobals())

it('restores marked external profile metadata alongside older visualizations', () => {
  const snapshot = {
    version: 1, activeId: 'chat-0001', chats: [{
      id: 'chat-0001', sessionId: 'session-0001', title: 'Steckbrief',
      createdAt: '2027-01-02T00:00:00Z', updatedAt: '2027-01-02T00:00:00Z', isLoading: false,
      messages: [{ id: 'answer-0001', role: 'assistant', content: 'Antwort',
        visualization: { map: [], timeline: [], profile: [wikidataProfile] } }],
    }],
  }
  vi.stubGlobal('localStorage', { getItem: vi.fn((key: string) => key === CHAT_STORAGE_KEY ? JSON.stringify(snapshot) : null) })
  expect(restoreChats().snapshot?.chats[0].messages[0].visualization?.profile).toEqual([wikidataProfile])
})

it('restores a network with UUIDs and edge evidence', () => {
  const snapshot = {
    version: 1, activeId: 'chat-0001', chats: [{
      id: 'chat-0001', sessionId: 'session-0001', title: 'Netzwerk',
      createdAt: '2027-01-02T00:00:00Z', updatedAt: '2027-01-02T00:00:00Z', isLoading: false,
      messages: [{ id: 'answer-0001', role: 'assistant', content: 'Antwort',
        visualization: { map: [], timeline: [], network: [personNetwork] } }],
    }],
  }
  vi.stubGlobal('localStorage', { getItem: vi.fn((key: string) => key === CHAT_STORAGE_KEY ? JSON.stringify(snapshot) : null) })
  expect(restoreChats().snapshot?.chats[0].messages[0].visualization?.network).toEqual([personNetwork])
})
