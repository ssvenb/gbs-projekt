import { afterEach, describe, expect, it, vi } from 'vitest'
import { sendChatMessage, streamChatMessage } from './chatApi'

const sessionId = crypto.randomUUID()

function streamResponse() {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(new TextEncoder().encode('event: done\ndata: {}\n\n'))
      controller.close()
    },
  })
  return new Response(body, { headers: { 'Content-Type': 'text/event-stream' } })
}

function sentBody(fetch: ReturnType<typeof vi.fn>, call: number) {
  return JSON.parse((fetch.mock.calls[call][1] as RequestInit).body as string)
}

describe('chat session', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('sends the same session id with every question of a conversation', async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce(Response.json({ answer: 'A', sources: [], visualization: { map: [], timeline: [] } }))
      .mockResolvedValueOnce(streamResponse())
    vi.stubGlobal('fetch', fetch)

    await sendChatMessage('Erste Frage', sessionId)
    await streamChatMessage('Zweite Frage', sessionId, () => {})

    expect(sessionId).toMatch(/^[0-9a-f-]{36}$/)
    expect(sentBody(fetch, 0)).toEqual({ message: 'Erste Frage', session_id: sessionId })
    expect(sentBody(fetch, 1)).toEqual({ message: 'Zweite Frage', session_id: sessionId })
  })
})

 it('returns a safe German error for a failed non-streaming request', async () => {
   vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('secret-provider-detail', { status: 503 })))
   await expect(sendChatMessage('Frage', sessionId)).rejects.toThrow('Der KI-Dienst ist derzeit nicht verfügbar.')
   vi.unstubAllGlobals()
 })
