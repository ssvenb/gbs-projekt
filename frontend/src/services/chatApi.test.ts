import { afterEach, describe, expect, it, vi } from 'vitest'
import { sendChatMessage, sessionId, streamChatMessage } from './chatApi'

function streamResponse() {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(new TextEncoder().encode('event: done\ndata: {}\n\n'))
      controller.close()
    },
  })
  return new Response(body, { headers: { 'Content-Type': 'text/event-stream' } })
}

function visualizationResponse(visualization: unknown) {
  const events = `event: visualization\ndata: ${JSON.stringify({ visualization })}\n\nevent: done\ndata: {}\n\n`
  return new Response(events, { headers: { 'Content-Type': 'text/event-stream' } })
}

function sentBody(fetch: ReturnType<typeof vi.fn>, call: number) {
  return JSON.parse((fetch.mock.calls[call][1] as RequestInit).body as string)
}

describe('chat session', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('sends the same session id with every question of a page load', async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce(Response.json({ answer: 'A', sources: [], visualization: { map: [], timeline: [] } }))
      .mockResolvedValueOnce(streamResponse())
    vi.stubGlobal('fetch', fetch)

    await sendChatMessage('Erste Frage')
    await streamChatMessage('Zweite Frage', () => {})

    expect(sessionId).toMatch(/^[0-9a-f-]{36}$/)
    expect(sentBody(fetch, 0)).toEqual({ message: 'Erste Frage', session_id: sessionId })
    expect(sentBody(fetch, 1)).toEqual({ message: 'Zweite Frage', session_id: sessionId })
  })
})

describe('external profiles', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('delivers Wikidata profiles with their external source', async () => {
    const profile = [{ source: { name: 'Wikidata', external: true }, profile: { qid: 'Q1735093', label: 'Kaspar Schlick' } }]
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(visualizationResponse({ map: [], timeline: [], profile })))
    const onEvent = vi.fn()

    await streamChatMessage('Wer war Kaspar Schlick?', onEvent)

    expect(onEvent).toHaveBeenCalledWith({
      event: 'visualization', data: { visualization: { map: [], timeline: [], profile } },
    })
  })
})
