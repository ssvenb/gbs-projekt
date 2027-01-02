import { afterEach, describe, expect, it, vi } from 'vitest'
import { sendChatMessage, streamChatMessage } from './chatApi'
import { personNetwork } from '../test/networkFixture'
import type { StreamEvent } from '../types/stream'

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

function visualizationResponse(visualization: unknown) {
  const events = `event: visualization\ndata: ${JSON.stringify({ visualization })}\n\nevent: done\ndata: {}\n\n`
  return new Response(events, { headers: { 'Content-Type': 'text/event-stream' } })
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

  it('keeps network data in JSON and in the final ordered SSE visualization event', async () => {
    const visualization = { map: [], timeline: [], network: [personNetwork] }
    const frames = [
      ['tool_end', { id: 'network', status: 'success' }],
      ['answer_delta', { text: 'Personen im Netzwerk' }],
      ['sources', { sources: [] }],
      ['visualization', { visualization }],
      ['done', {}],
    ].map(([event, data]) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`).join('')
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        const bytes = new TextEncoder().encode(frames)
        const split = frames.indexOf('event: visualization') + 18
        controller.enqueue(bytes.slice(0, split))
        controller.enqueue(bytes.slice(split))
        controller.close()
      },
    })
    const fetch = vi.fn()
      .mockResolvedValueOnce(Response.json({ answer: 'Personen im Netzwerk', sources: [], visualization }))
      .mockResolvedValueOnce(new Response(body, { headers: { 'Content-Type': 'text/event-stream' } }))
    vi.stubGlobal('fetch', fetch)

    expect((await sendChatMessage('Netzwerk', sessionId)).visualization.network).toEqual([personNetwork])
    const events: StreamEvent[] = []
    await streamChatMessage('Netzwerk', sessionId, (event) => events.push(event))
    expect(events.map((event) => event.event)).toEqual([
      'tool_end', 'answer_delta', 'sources', 'visualization', 'done',
    ])
    const network = events.find((event) => event.event === 'visualization')
    expect(network?.data.visualization.network?.[0].nodes).toEqual(personNetwork.nodes)
    expect(network?.data.visualization.network?.[0].edges).toEqual(personNetwork.edges)
  })
})

describe('external profiles', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('delivers Wikidata profiles with their external source', async () => {
    const profile = [{ source: { name: 'Wikidata', external: true }, profile: { qid: 'Q1735093', label: 'Kaspar Schlick' } }]
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(visualizationResponse({ map: [], timeline: [], profile })))
    const onEvent = vi.fn()

    await streamChatMessage('Wer war Kaspar Schlick?', sessionId, onEvent)

    expect(onEvent).toHaveBeenCalledWith({
      event: 'visualization', data: { visualization: { map: [], timeline: [], profile } },
    })
  })
})
 it('returns a safe German error for a failed non-streaming request', async () => {
   vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('secret-provider-detail', { status: 503 })))
   await expect(sendChatMessage('Frage', sessionId)).rejects.toThrow('Der KI-Dienst ist derzeit nicht verfügbar.')
   vi.unstubAllGlobals()
 })
