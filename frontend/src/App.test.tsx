import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { ChatMessage } from './components/ChatMessage'
import type { TokenUsage } from './types/chat'
import type { Source } from './types/source'
import type { StreamEvent } from './types/stream'
import type { TimelineBucket, TimelineLookupResponse, TimelineRegest, TimelineResult, Visualization } from './types/visualization'
import { wikidataProfile } from './test/profileFixture'
import { personNetwork } from './test/networkFixture'

vi.mock(import('./components/ChatMessage'), async (importOriginal) => {
  const actual = await importOriginal()
  return { ChatMessage: vi.fn(actual.ChatMessage) }
})

const FIRST = '[RI XIII] H. 4 n. 41'
const SECOND = 'Chmel n. 558'
const EXTRA = '[RI XIII] Suppl. 1 n. 147a'
const INVENTED = '[RI XIII] H. 4 n. 99999'
const REJECTED = 'Die Antwort konnte nicht ausgegeben werden, da sie nicht belegte Regestennummern enthält.'
const URL = 'https://www.regesta-imperii.de/id/1442-05-30_1_0_13_0_0_558_558'
const EXAMPLE = 'Welche Urkunden wurden 1471 in Regensburg ausgestellt? Nenne höchstens fünf Beispiele mit Quellen.'
const GENERIC_ERROR = 'Die Antwort konnte nicht erstellt werden. Bitte versuche es erneut.'
const SERVICE_ERROR = 'Der Chat-Dienst ist gerade nicht verfügbar. Bitte versuche es später erneut.'

function source(identifier: string, fields: Partial<Source> = {}): Source {
  return {
    identifier,
    url: null,
    exchange_identifier: null,
    urn: null,
    date: null,
    start_date: null,
    end_date: null,
    date_uncertain: null,
    place: null,
    place_original: null,
    place_inferred: null,
    summary: null,
    summary_truncated: null,
    text: null,
    text_truncated: null,
    original_date: null,
    archival_history: null,
    verso_note: null,
    footnotes: null,
    entities: [],
    roles: [],
    duplicates: [],
    cited: false,
    ...fields,
  }
}

function sseFrame(event: string, data: unknown) {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`
}

function stream(answer: string, sources: Source[], visualization?: Visualization, usage?: TokenUsage): Response {
  const events: StreamEvent[] = [
    { event: 'answer_delta', data: { text: answer } },
    { event: 'sources', data: { sources } },
  ]
  if (visualization) events.push({ event: 'visualization', data: { visualization } })
  if (usage) events.push({ event: 'usage', data: usage })
  events.push({ event: 'done', data: {} })

  const frames = events.map((event) => sseFrame(event.event, event.data)).join('')
  const split = frames.indexOf('event: visualization') + 'event: visual'.length
  const encoder = new TextEncoder()
  const body = new ReadableStream({
    start(controller) {
      controller.enqueue(encoder.encode(frames.slice(0, split)))
      controller.enqueue(encoder.encode(frames.slice(split)))
      controller.close()
    },
  })
  return new Response(body, { headers: { 'Content-Type': 'text/event-stream' } })
}

function send(question: string) {
  fireEvent.change(screen.getByRole('textbox'), { target: { value: question } })
  fireEvent.click(screen.getByRole('button', { name: 'Senden' }))
}

function sourcesPanel() {
  return screen.getByRole('tabpanel', { name: 'Quellenansicht' })
}

function stubChat(...responses: Response[]) {
  const fetch = vi.fn()
  for (const response of responses) fetch.mockResolvedValueOnce(response)
  vi.stubGlobal('fetch', (url: string, init?: RequestInit) => url === '/api/model'
    ? Promise.resolve(Response.json({ model: 'configured-model' })) : fetch(url, init))
  return fetch
}

function chatAction(title: string, action: string) {
  fireEvent.click(screen.getByRole('button', { name: `Chat-Aktionen: ${title}` }))
  fireEvent.click(screen.getByRole('menuitem', { name: action }))
}

describe('chat', () => {
  beforeEach(() => {
    // jsdom does not implement the browser's modal top layer or native focus behavior.
    Object.defineProperties(HTMLDialogElement.prototype, {
      showModal: { configurable: true, value: function (this: HTMLDialogElement) { this.setAttribute('open', '') } },
      close: { configurable: true, value: function (this: HTMLDialogElement) { this.removeAttribute('open') } },
    })
    const storage = new Map<string, string>()
    storage.set('regesta-chatbot.transparency-seen', 'true')
    vi.stubGlobal('localStorage', {
      getItem: vi.fn((key: string) => storage.get(key) ?? null),
      setItem: vi.fn((key: string, value: string) => storage.set(key, value)),
    })
    Object.defineProperties(Element.prototype, {
      scrollTo: { configurable: true, value: vi.fn() },
      scrollIntoView: { configurable: true, value: vi.fn() },
    })
  })

  afterEach(() => {
    cleanup()
    Reflect.deleteProperty(HTMLDialogElement.prototype, 'showModal')
    Reflect.deleteProperty(HTMLDialogElement.prototype, 'close')
    Reflect.deleteProperty(Element.prototype, 'scrollTo')
    Reflect.deleteProperty(Element.prototype, 'scrollIntoView')
    vi.unstubAllGlobals()
    vi.mocked(ChatMessage).mockClear()
    vi.restoreAllMocks()
  })

  it('opens KI-Transparenz on first visit and keeps a small entry directly below the header', async () => {
    localStorage.setItem('regesta-chatbot.transparency-seen', 'false')
    stubChat()
    const view = render(<App />)
    const entry = screen.getByRole<HTMLButtonElement>('button', { name: 'Mehr erfahren' })
    const note = entry.closest('.transparency-note')!
    expect(note.previousElementSibling?.tagName).toBe('HEADER')
    expect(note.textContent).toContain('KI-generierte Antworten können Fehler enthalten.')
    const dialog = screen.getByRole('dialog', { name: 'KI-Transparenz' })
    expect(within(dialog).getByText(/Regesta Imperii und LLM-Ergänzung/)).toBeTruthy()
    expect(await within(dialog).findByText((_, element) => element?.tagName === 'P' &&
      element.textContent === 'Aktives Modell: configured-model')).toBeTruthy()
    fireEvent.keyDown(dialog, { key: 'Escape' })
    expect(screen.queryByRole('dialog', { name: 'KI-Transparenz' })).toBeNull()
    expect(localStorage.getItem('regesta-chatbot.transparency-seen')).toBe('true')
    expect(document.activeElement).toBe(entry)
    view.unmount()
    render(<App />)
    expect(screen.queryByRole('dialog', { name: 'KI-Transparenz' })).toBeNull()
    const reopen = screen.getByRole<HTMLButtonElement>('button', { name: 'Mehr erfahren' })
    reopen.focus()
    fireEvent.click(reopen)
    expect(screen.getByRole('dialog', { name: 'KI-Transparenz' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Verstanden' }))
    expect(document.activeElement).toBe(reopen)
  })

  it('submits a focused example through the normal stream path only once while loading', async () => {
    let controller!: ReadableStreamDefaultController<Uint8Array>
    const fetch = stubChat(new Response(new ReadableStream({ start(c) { controller = c } })))
    render(<App />)
    const example = screen.getByRole<HTMLButtonElement>('button', { name: EXAMPLE })
    expect(example.disabled).toBe(false)
    example.focus()
    expect(document.activeElement).toBe(example)
    act(() => { example.click(); example.click() })
    expect(fetch).toHaveBeenCalledOnce()
    expect(JSON.parse(fetch.mock.calls[0][1].body).message).toBe(EXAMPLE)
    expect(screen.getByText(EXAMPLE, { selector: '.message.user p' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: EXAMPLE })).toBeNull()
    expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(true)
    await act(async () => {
      controller.enqueue(new TextEncoder().encode(sseFrame('answer_delta', { text: 'Beispielantwort' }) + sseFrame('done', {})))
      controller.close()
    })
    expect(await screen.findByText('Beispielantwort')).toBeTruthy()
  })

  it('shows examples again in a new empty chat and hides them in the earlier conversation', async () => {
    stubChat(stream('Antwort', []))
    render(<App />)
    expect(screen.getAllByRole('button', { name: /Nenne/ }).length).toBe(3)
    fireEvent.click(screen.getByRole('button', { name: EXAMPLE }))
    await screen.findByText('Antwort')
    fireEvent.click(screen.getByRole('button', { name: 'Neuer Chat' }))
    expect(screen.getByRole('button', { name: EXAMPLE })).toBeTruthy()
    fireEvent.click(within(screen.getByRole('navigation', { name: 'Chats' }))
      .getByRole('button', { name: /^Welche Urkunden wurden 1471 in Regensburg/ }))
    expect(screen.queryByRole('button', { name: EXAMPLE })).toBeNull()
  })

  it.each([
    [503, SERVICE_ERROR],
    [504, 'Die Anfrage hat zu lange gedauert. Bitte versuche es erneut.'],
    [500, GENERIC_ERROR],
  ])('shows a safe chat error for HTTP %s', async (status, expected) => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    stubChat(new Response('private backend detail', { status }))
    render(<App />)
    send('Frage')
    expect(await screen.findByText(expected)).toBeTruthy()
    expect(screen.queryByText(/private backend detail/)).toBeNull()
  })

  it('distinguishes a fetch connection failure and keeps its diagnostic in the console', async () => {
    const logged = vi.spyOn(console, 'error').mockImplementation(() => {})
    stubChat().mockRejectedValueOnce(new TypeError('private connection detail'))
    render(<App />)
    send('Frage')
    expect(await screen.findByText(/Keine Verbindung zum Chat/)).toBeTruthy()
    expect(logged).toHaveBeenCalledWith('Streaming request failed:', expect.objectContaining({ cause: expect.any(TypeError) }))
  })

  it('keeps an empty search answer as a completed reply, not a service error', async () => {
    stubChat(stream('Für diese Suche wurden keine passenden Regesten gefunden.', []))
    render(<App />)
    send('Eng begrenzte Frage')
    expect(await screen.findByText('Für diese Suche wurden keine passenden Regesten gefunden.')).toBeTruthy()
    await waitFor(() => expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false))
    const reply = vi.mocked(ChatMessage).mock.calls.map(([props]) => props.message)
      .findLast((message) => message.content === 'Für diese Suche wurden keine passenden Regesten gefunden.')
    expect(reply?.completionStatus).toBe('completed')
  })

  it('hides unknown stream details and allows a retry in the same chat', async () => {
    const logged = vi.spyOn(console, 'error').mockImplementation(() => {})
    const fetch = stubChat(new Response(sseFrame('error', { message: 'private database host' }) + sseFrame('done', {})),
      stream('Antwort nach erneutem Versuch', []))
    render(<App />)
    send('Erste Frage')
    expect(await screen.findByText(GENERIC_ERROR)).toBeTruthy()
    expect(screen.queryByText('private database host')).toBeNull()
    expect(logged).toHaveBeenCalledWith('Chat stream reported an error:', { message: 'private database host' })
    await waitFor(() => expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false))
    send('Erneute Frage')
    expect(await screen.findByText('Antwort nach erneutem Versuch')).toBeTruthy()
    expect(fetch).toHaveBeenCalledTimes(2)
    expect(JSON.parse(fetch.mock.calls[0][1].body).session_id).toBe(JSON.parse(fetch.mock.calls[1][1].body).session_id)
  })

  it('shows the configured model in the header before a question and falls back safely', async () => {
    stubChat()
    const view = render(<App />)
    expect(await screen.findByText('Aktives Modell: configured-model')).toBeTruthy()
    expect(screen.getAllByText(/Aktives Modell:/)).toHaveLength(1)
    view.unmount()
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
    render(<App />)
    expect(screen.getByText('Aktives Modell: nicht verfügbar')).toBeTruthy()
  })

  it('keeps same-name calls distinct and marks only normalized repeats', async () => {
    const frames = [
      sseFrame('tool_start', { id: 'one', name: 'search_regesta', arguments: { heft: '4', date_from: '1442' } }),
      sseFrame('tool_end', { id: 'one', status: 'success', summary: { total: 2, items_returned: 2 } }),
      sseFrame('tool_start', { id: 'two', name: 'search_regesta', arguments: { date_from: '1442', heft: '4' } }),
      sseFrame('tool_end', { id: 'two', status: 'error', summary: { error: { code: 'invalid_parameter', message: 'Ungültig' } } }),
      sseFrame('tool_start', { id: 'three', name: 'search_regesta', arguments: { heft: '5' } }),
      sseFrame('tool_end', { id: 'three', status: 'success', summary: { total: 0 } }),
      sseFrame('answer_delta', { text: 'Antwort' }), sseFrame('done', {}),
    ].join('')
    stubChat(new Response(frames))
    render(<App />)
    send('Frage')
    await screen.findByText('Antwort')
    const items = screen.getAllByRole('listitem').filter((item) => item.classList.contains('agent-tool-item'))
    expect(items).toHaveLength(3)
    expect(items[0].textContent).not.toContain('Wiederholt')
    expect(items[1].textContent).toContain('Wiederholt')
    expect(items[2].textContent).not.toContain('Wiederholt')
    fireEvent.click(within(items[0]).getByText('search_regesta'))
    expect(within(items[0]).getByText(/items_returned/)).toBeTruthy()
    fireEvent.click(within(items[1]).getByText('search_regesta'))
    expect(within(items[1]).getByText(/Ungültig/)).toBeTruthy()
    fireEvent.click(within(items[1]).getByText('search_regesta'))
    expect(items[1].querySelector('details')?.open).toBe(false)
    const latest = vi.mocked(ChatMessage).mock.calls.map(([props]) => props.message).findLast((m) => m.content === 'Antwort')!
    expect(latest.activities?.map((a) => a.id)).toEqual(['one', 'two', 'three'])
    expect(latest.activities?.[1].status).toBe('error')
  })

  it('groups reasoning and parallel tool calls by explicit round in received order', async () => {
    let controller!: ReadableStreamDefaultController<Uint8Array>
    stubChat(new Response(new ReadableStream({ start(c) { controller = c } })))
    render(<App />)
    send('Frage')
    await act(async () => {
      controller.enqueue(new TextEncoder().encode([
        sseFrame('round_start', { round: 1 }),
        sseFrame('reasoning_delta', { text: 'Erster Gedanke' }),
        sseFrame('tool_start', { id: 'a', name: 'search_regesta', arguments: { heft: '4' } }),
        sseFrame('tool_start', { id: 'b', name: 'count_regesta', arguments: { group_by: 'year' } }),
        sseFrame('tool_end', { id: 'a', status: 'success', summary: { total: 3 } }),
        sseFrame('tool_end', { id: 'b', status: 'success', summary: { total_regesta: 3 } }),
        sseFrame('round_start', { round: 2 }),
        sseFrame('tool_start', { id: 'c', name: 'get_regest', arguments: { identifier: FIRST } }),
      ].join('')))
    })
    const steps = screen.getAllByText(/Schritt [12]/).map((label) => label.closest('details')!)
    expect(steps).toHaveLength(2)
    expect(steps[0].textContent).toContain('Erster Gedanke')
    expect(steps[0].textContent).toContain('search_regesta')
    expect(steps[0].textContent).toContain('count_regesta')
    expect(steps[0].textContent).not.toContain('get_regest')
    expect(steps[1].textContent).toContain('get_regest')
    expect(steps[1].textContent).not.toContain('Erster Gedanke')
    expect(steps[0].open).toBe(false)
    expect(steps[1].open).toBe(true)
    await act(async () => {
      controller.enqueue(new TextEncoder().encode(sseFrame('tool_end', { id: 'c', status: 'success', summary: { identifier: FIRST } }) +
        sseFrame('answer_delta', { text: 'Antwort' }) + sseFrame('done', {})))
      controller.close()
    })
    expect(screen.getAllByText(/Schritt [12]/).map((label) => label.closest('details')!.open)).toEqual([false, false])
    const first = screen.getByText('Schritt 1').closest('details')!
    fireEvent.click(first.querySelector('summary')!)
    expect(first.open).toBe(true)
    const tool = within(first).getByText('search_regesta').closest('details')!
    fireEvent.click(tool.querySelector('summary')!)
    expect(tool.open).toBe(true)
    expect(within(tool).getByText(/"heft"/)).toBeTruthy()
  })

  it('collapses a failed reasoning step and keeps tool-only steps visible', async () => {
    stubChat(new Response(sseFrame('round_start', { round: 1 }) +
      sseFrame('tool_start', { id: 'a', name: 'search_regesta', arguments: {} }) +
      sseFrame('tool_end', { id: 'a', status: 'error', summary: { error: { code: 'invalid_parameter' } } }) +
      sseFrame('error', { message: 'Dienstfehler' }) + sseFrame('done', {})))
    render(<App />)
    send('Fehlerfrage')
    await screen.findByText(GENERIC_ERROR)
    expect(screen.getByText('Schritt 1').closest('details')!.open).toBe(false)
    expect(screen.getByText('search_regesta')).toBeTruthy()
  })

  it('toggles agent details globally and restores the preference', async () => {
    stubChat(new Response(sseFrame('round_start', { round: 1 }) + sseFrame('reasoning_delta', { text: 'Gedanke' }) +
      sseFrame('answer_delta', { text: 'Antwort' }) + sseFrame('done', {})))
    const view = render(<App />)
    send('Frage')
    await screen.findByText('Antwort')
    expect(screen.getByText('Schritt 1')).toBeTruthy()
    fireEvent.click(screen.getByText('Einstellungen'))
    const toggle = screen.getByRole<HTMLInputElement>('checkbox', { name: 'Gedankengang und Tool-Aufrufe anzeigen' })
    fireEvent.click(toggle)
    expect(screen.queryByText('Schritt 1')).toBeNull()
    expect(localStorage.getItem('regesta-chatbot.show-agent-activity')).toBe('false')
    view.unmount()
    render(<App />)
    expect(screen.queryByText('Schritt 1')).toBeNull()
    fireEvent.click(screen.getByText('Einstellungen'))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Gedankengang und Tool-Aufrufe anzeigen' }))
    expect(screen.getByText('Schritt 1')).toBeTruthy()
  })

  it('copies only visible answer and cited sources, including URL when supplied', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } })
    stubChat(new Response(sseFrame('answer_delta', { text: '**Antwort**' }) +
      sseFrame('sources', { sources: [source(FIRST, { cited: true, url: URL }), source(SECOND)] }) +
      sseFrame('metadata', { model: 'private-model', duration_seconds: 2 }) + sseFrame('done', {})),
      stream('Antwort ohne Quellen', []))
    render(<App />)
    send('Erste Frage')
    await screen.findByText('Antwort')
    fireEvent.click(screen.getByRole('button', { name: 'Antwort kopieren' }))
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(`Antwort\n\n${FIRST} (${URL})`))
    expect(writeText.mock.calls[0][0]).not.toContain('private-model')
    await waitFor(() => expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false))
    send('Zweite Frage')
    await screen.findByText('Antwort ohne Quellen')
    fireEvent.click(screen.getAllByRole('button', { name: 'Antwort kopieren' })[1])
    await waitFor(() => expect(writeText).toHaveBeenLastCalledWith('Antwort ohne Quellen'))
  })

  it('copies a failed visible reply safely when no sources exist', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } })
    stubChat(new Response(sseFrame('error', { message: 'Die Anfrage ist fehlgeschlagen.' }) + sseFrame('done', {})))
    render(<App />)
    send('Frage')
    await screen.findByText(GENERIC_ERROR)
    fireEvent.click(screen.getByRole('button', { name: 'Antwort kopieren' }))
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(GENERIC_ERROR))
  })

  it('combines duration and optional token usage on one muted line', async () => {
    stubChat(new Response(sseFrame('answer_delta', { text: 'Antwort' }) +
      sseFrame('usage', { input_tokens: 98793, output_tokens: 3592, llm_calls: 5 }) +
      sseFrame('metadata', { model: 'historical-model', duration_seconds: 34.1 }) + sseFrame('done', {})))
    render(<App />)
    send('Frage')
    expect(await screen.findByText('34,1 s')).toBeTruthy()
    expect(screen.queryByText('historical-model')).toBeNull()
    fireEvent.click(screen.getByText('Einstellungen'))
    const checkbox = screen.getByRole<HTMLInputElement>('checkbox', { name: 'Token-Verbrauch anzeigen' })
    fireEvent.click(checkbox)
    expect(screen.getByText('34,1 s · 98.793 Input-Tokens · 3.592 Output-Tokens · 5 LLM-Aufrufe')).toBeTruthy()
    expect(screen.queryByText('34,1 s')).toBeNull()
    fireEvent.click(checkbox)
    expect(screen.getByText('34,1 s')).toBeTruthy()
  })

  describe('persisted chats', () => {
    const storageKey = 'regesta-chatbot.chats.v1'
    function savedChat(id: string, title: string) {
      return { id, sessionId: `session-${id}`, title, createdAt: '2027-01-01T10:00:00Z',
        updatedAt: '2027-01-01T11:00:00Z', isLoading: false,
        messages: [{ id: `${id}-user`, role: 'user', content: title }, {
          id: `${id}-answer`, role: 'assistant', content: `Antwort ${title}`, completionStatus: 'completed',
          reasoning: 'Gedanken', sources: [source(FIRST, { cited: true })],
          activities: [{ id: 'tool-1', toolName: 'search_regesta', status: 'success' }],
          usage: { input_tokens: 10, output_tokens: 4, llm_calls: 1 },
          visualization: { map: [{ total: 1, offset: 0, limit: 25, truncated: false, without_place: 0,
            query: { heft: '4', date_from: null, date_to: null, limit: 25, offset: 0 },
            items: [{ place: 'Mainz', regesta: 1, inferred: 0, first_date: null, last_date: null, latitude: null, longitude: null }] }],
            timeline: [{ total: 1, offset: 0, limit: 25, truncated: false, total_regesta: 1,
              query: { heft: '4', date_from: null, date_to: null, limit: 25, offset: 0, group_by: 'year', place: null, entity_uuid: null, include_subentries: false },
              items: [{ group: '1442', regesta: 1, source: null, start_year: 1442, end_year: 1442, uncertain: false }] }] },
        }] }
    }
    function seed() {
      const chats = [savedChat('chat-0001', 'Erster Chat'), savedChat('chat-0002', 'Zweiter Chat')]
      localStorage.setItem(storageKey, JSON.stringify({ version: 1, chats, activeId: chats[1].id }))
      return chats
    }
    function snapshot() { return JSON.parse(localStorage.getItem(storageKey)!) }
    afterEach(() => { vi.restoreAllMocks(); vi.useRealTimers() })

    it('opens the overflow menu without switching chats and supports keyboard dismissal', () => {
      seed()
      render(<App />)
      const trigger = screen.getByRole('button', { name: 'Chat-Aktionen: Erster Chat' })
      fireEvent.click(trigger)
      expect(trigger.getAttribute('aria-expanded')).toBe('true')
      expect(screen.getByRole('button', { name: 'Zweiter Chat' }).getAttribute('aria-current')).toBe('page')
      expect(document.activeElement).toBe(screen.getByRole('menuitem', { name: 'Umbenennen' }))
      fireEvent.keyDown(document.activeElement!, { key: 'ArrowDown' })
      expect(document.activeElement).toBe(screen.getByRole('menuitem', { name: 'JSON exportieren' }))
      fireEvent.keyDown(document.activeElement!, { key: 'End' })
      expect(document.activeElement).toBe(screen.getByRole('menuitem', { name: 'Löschen' }))
      fireEvent.keyDown(document.activeElement!, { key: 'Home' })
      expect(document.activeElement).toBe(screen.getByRole('menuitem', { name: 'Umbenennen' }))
      fireEvent.keyDown(document.activeElement!, { key: 'Escape' })
      expect(screen.queryByRole('menu')).toBeNull()
      expect(document.activeElement).toBe(trigger)
      fireEvent.click(trigger)
      fireEvent.pointerDown(screen.getByRole('heading', { name: 'Regesta Imperii' }))
      expect(screen.queryByRole('menu')).toBeNull()
      fireEvent.click(trigger)
      fireEvent.click(trigger)
      expect(screen.queryByRole('menu')).toBeNull()
    })

    it('focuses and traps the rename dialog, submits its form, and restores focus', async () => {
      seed()
      render(<App />)
      chatAction('Erster Chat', 'Umbenennen')
      expect(screen.queryByRole('menu')).toBeNull()
      const dialog = screen.getByRole('dialog', { name: 'Chat umbenennen' })
      const input = within(dialog).getByRole<HTMLInputElement>('textbox', { name: 'Chat-Titel' })
      expect(document.activeElement).toBe(input)
      expect(input.value).toBe('Erster Chat')
      fireEvent.keyDown(input, { key: 'Tab', shiftKey: true })
      expect(document.activeElement).toBe(within(dialog).getByRole('button', { name: 'Speichern' }))
      fireEvent.keyDown(document.activeElement!, { key: 'Tab' })
      expect(document.activeElement).toBe(input)
      fireEvent.change(input, { target: { value: 'Neuer Titel' } })
      // Enter invokes native form submission; jsdom does not synthesize that default action.
      fireEvent.keyDown(input, { key: 'Enter' })
      fireEvent.submit(input.closest('form')!)
      expect(screen.queryByRole('dialog')).toBeNull()
      await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Chat-Aktionen: Neuer Titel' })))
      expect(screen.getByRole('button', { name: 'Zweiter Chat' }).getAttribute('aria-current')).toBe('page')
      chatAction('Neuer Titel', 'Umbenennen')
      fireEvent.change(screen.getByRole('textbox', { name: 'Chat-Titel' }), { target: { value: 'Nicht speichern' } })
      fireEvent.click(screen.getByRole('button', { name: 'Abbrechen' }))
      await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Chat-Aktionen: Neuer Titel' })))
      chatAction('Neuer Titel', 'Umbenennen')
      fireEvent.keyDown(screen.getByRole('textbox', { name: 'Chat-Titel' }), { key: 'Escape' })
      await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Chat-Aktionen: Neuer Titel' })))
    })

    it('defaults deletion to cancel, ignores background clicks, and restores focus after deletion', async () => {
      seed()
      render(<App />)
      chatAction('Zweiter Chat', 'Löschen')
      const dialog = screen.getByRole('dialog', { name: 'Chat löschen?' })
      expect(dialog.textContent).toContain('„Zweiter Chat“')
      expect(dialog.textContent).toContain('nicht rückgängig')
      expect(document.activeElement).toBe(within(dialog).getByRole('button', { name: 'Abbrechen' }))
      fireEvent.click(dialog)
      expect(screen.getByRole('dialog')).toBeTruthy()
      expect(screen.getByRole('button', { name: 'Zweiter Chat' })).toBeTruthy()
      fireEvent.keyDown(dialog, { key: 'Escape' })
      await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Chat-Aktionen: Zweiter Chat' })))
      chatAction('Zweiter Chat', 'Löschen')
      fireEvent.click(screen.getByRole('button', { name: 'Löschen' }))
      expect(screen.queryByRole('dialog')).toBeNull()
      await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Erster Chat' })))
      chatAction('Erster Chat', 'Löschen')
      fireEvent.click(screen.getByRole('button', { name: 'Löschen' }))
      await waitFor(() => expect(document.activeElement?.getAttribute('aria-current')).toBe('page'))
    })

    it('generates and persists a short title only after a successful response', async () => {
      let controller!: ReadableStreamDefaultController<Uint8Array>
      const fetch = stubChat(new Response(new ReadableStream({ start(c) { controller = c } })))
      render(<App />)
      send('Bitte erkläre mir die Regesten Friedrichs III.?')
      expect(screen.queryByRole('button', { name: 'die Regesten Friedrichs III' })).toBeNull()
      await act(async () => {
        controller.enqueue(new TextEncoder().encode(sseFrame('answer_delta', { text: 'Eine Erklärung.' }) + sseFrame('done', {})))
        controller.close()
      })
      expect(await screen.findByRole('button', { name: 'die Regesten Friedrichs III' })).toBeTruthy()
      await waitFor(() => expect(snapshot().chats[0].titleOrigin).toBe('automatic'))
      expect(snapshot().chats[0].title).toBe('die Regesten Friedrichs III')
      expect(fetch).toHaveBeenCalledOnce()
    })

    it('keeps the provisional fallback when the initial response fails', async () => {
      stubChat(new Response(sseFrame('error', { message: 'Dienstfehler' }) + sseFrame('done', {})))
      render(<App />)
      send('Bitte erkläre mir Regesten?')
      await screen.findByText(GENERIC_ERROR)
      await waitFor(() => expect(snapshot().chats[0].isLoading).toBe(false))
      expect(snapshot().chats[0].title).toBe('Bitte erkläre mir Regesten?')
      expect(snapshot().chats[0].titleOrigin).toBe('provisional')
    })

    it('never overwrites a manual title, including during streaming and after reload', async () => {
      let controller!: ReadableStreamDefaultController<Uint8Array>
      stubChat(new Response(new ReadableStream({ start(c) { controller = c } })), stream('Zweite Antwort', []))
      const view = render(<App />)
      send('Bitte erkläre mir Regesten?')
      chatAction('Bitte erkläre mir Regesten?', 'Umbenennen')
      fireEvent.change(screen.getByRole('textbox', { name: 'Chat-Titel' }), { target: { value: '  Meine   Recherche  ' } })
      fireEvent.submit(screen.getByRole('button', { name: 'Speichern' }).closest('form')!)
      expect(screen.getByRole('button', { name: 'Meine Recherche …' })).toBeTruthy()
      await act(async () => {
        controller.enqueue(new TextEncoder().encode(sseFrame('answer_delta', { text: 'Erste Antwort' }) + sseFrame('done', {})))
        controller.close()
      })
      await waitFor(() => expect(snapshot().chats[0].titleOrigin).toBe('manual'))
      expect(snapshot().chats[0].title).toBe('Meine Recherche')
      view.unmount()
      render(<App />)
      expect(screen.getByRole('button', { name: 'Meine Recherche' })).toBeTruthy()
      send('Nächste Frage')
      await screen.findByText('Zweite Antwort')
      expect(screen.getByRole('button', { name: 'Meine Recherche' })).toBeTruthy()
    })

    it('rejects empty rename input and supports keyboard cancellation', () => {
      seed()
      render(<App />)
      chatAction('Erster Chat', 'Umbenennen')
      const input = screen.getByRole('textbox', { name: 'Chat-Titel' })
      expect(input.getAttribute('maxlength')).toBe('60')
      fireEvent.change(input, { target: { value: '   ' } })
      fireEvent.click(screen.getByRole('button', { name: 'Speichern' }))
      expect(screen.getByRole('alert').textContent).toBe('Bitte gib einen Titel ein.')
      expect(input.getAttribute('aria-invalid')).toBe('true')
      expect(screen.getByRole('button', { name: 'Erster Chat' })).toBeTruthy()
      fireEvent.keyDown(input, { key: 'Escape' })
      expect(screen.queryByRole('textbox', { name: 'Chat-Titel' })).toBeNull()
    })

    it('exports the complete selected chat as UTF-8 JSON with a safe filename and no unknown fields', async () => {
      const chats = seed()
      const exported = { ...chats[0], title: '../../Recherche: ä/ß', apiKey: 'secret-top',
        messages: chats[0].messages.map((m) => ({ ...m, diagnostics: 'secret-diagnostic' })) }
      localStorage.setItem(storageKey, JSON.stringify({ version: 1, chats: [exported, chats[1]], activeId: chats[1].id }))
      const create = vi.fn((_blob: Blob) => { void _blob; return 'blob:chat-download' })
      const revoke = vi.fn()
      vi.stubGlobal('URL', class extends globalThis.URL {
        static createObjectURL = create
        static revokeObjectURL = revoke
      })
      let filename = ''
      const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
        filename = this.download
        expect(this.href).toBe('blob:chat-download')
      })
      render(<App />)
      chatAction('../../Recherche: ä/ß', 'JSON exportieren')
      expect(click).toHaveBeenCalledOnce()
      const blob = create.mock.calls[0][0] as unknown as Blob
      expect(blob.type).toBe('application/json;charset=utf-8')
      const raw = await new Promise<string>((resolve) => {
        const reader = new FileReader()
        reader.onload = () => resolve(reader.result as string)
        reader.readAsText(blob, 'UTF-8')
      })
      const data = JSON.parse(raw)
      expect(data.chat.title).toBe(exported.title)
      expect(data.chat.session_id).toBe(chats[0].sessionId)
      expect(data.chat.createdAt).toBe(chats[0].createdAt)
      expect(data.chat.updatedAt).toBe(chats[0].updatedAt)
      expect(data.chat.messages).toEqual(chats[0].messages)
      expect(raw).not.toContain('secret-top')
      expect(raw).not.toContain('secret-diagnostic')
      expect(raw).not.toContain('Zweiter Chat')
      expect(filename).toMatch(/^regesta-chat-[A-Za-z0-9-]+\.json$/)
      expect(document.querySelector('a[download]')).toBeNull()
      await waitFor(() => expect(revoke).toHaveBeenCalledWith('blob:chat-download'), { timeout: 2000 })
    })

    it('shows a safe non-blocking export error when downloads fail', () => {
      seed()
      vi.stubGlobal('URL', class extends globalThis.URL {
        static createObjectURL(): string { throw new Error('private-detail') }
      })
      render(<App />)
      chatAction('Erster Chat', 'JSON exportieren')
      expect(screen.getByRole('status').textContent).toContain('konnte nicht exportiert')
      expect(screen.queryByText('private-detail')).toBeNull()
      expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false)
    })

    it('restores and exports model and duration for an older chat', async () => {
      const chats = seed()
      const saved = { ...chats[0], messages: chats[0].messages.map((message, index) => index === 1
        ? { ...message, model: 'configured-model', durationSeconds: 12.4 } : message) }
      chats[0] = saved
      localStorage.setItem(storageKey, JSON.stringify({ version: 1, chats, activeId: chats[0].id }))
      const view = render(<App />)
      expect(screen.getByText('12,4 s')).toBeTruthy()
      expect(screen.queryByText(/configured-model ·/)).toBeNull()
      view.unmount()
      render(<App />)
      expect(screen.getByText('12,4 s')).toBeTruthy()
      const create = vi.fn((_blob: Blob) => { void _blob; return 'blob:metadata' })
      vi.stubGlobal('URL', class extends globalThis.URL { static createObjectURL = create; static revokeObjectURL = vi.fn() })
      vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
      chatAction('Erster Chat', 'JSON exportieren')
      const blob = create.mock.calls[0][0]
      const json = await new Promise<string>((resolve) => {
        const reader = new FileReader()
        reader.onload = () => resolve(reader.result as string)
        reader.readAsText(blob, 'UTF-8')
      })
      expect(JSON.parse(json).chat.messages[1]).toMatchObject({ model: 'configured-model', durationSeconds: 12.4 })
    })

    it('keeps older chats when optional tool details are malformed', () => {
      const chats = seed()
      const stored: { chats: Array<{ messages: Array<{ activities?: unknown }> }> } = JSON.parse(JSON.stringify({ chats }))
      stored.chats[0].messages[1].activities = [{ id: 'old', toolName: 'search_regesta', status: 'success', arguments: 'broken', summary: null }]
      localStorage.setItem(storageKey, JSON.stringify({ version: 1, chats: stored.chats, activeId: chats[0].id }))
      render(<App />)
      expect(screen.getByText('Antwort Erster Chat')).toBeTruthy()
      fireEvent.click(screen.getByText('search_regesta'))
      const item = screen.getByText('search_regesta').closest('.agent-tool-item')!
      expect(within(item as HTMLElement).getAllByText('Nicht verfügbar')).toHaveLength(2)
    })

    it('restores and exports structured tool activity details', async () => {
      const chats = seed()
      const activity = { id: 'tool-1', toolName: 'search_regesta', status: 'error',
        arguments: { date_from: 'bad' }, summary: { error: { code: 'invalid_parameter', parameter: 'date_from', message: 'Ungültiges Datum.' } } }
      chats[0].messages[1].activities = [activity]
      localStorage.setItem(storageKey, JSON.stringify({ version: 1, chats, activeId: chats[0].id }))
      const view = render(<App />)
      fireEvent.click(screen.getByText('search_regesta'))
      expect(screen.getByText(/Ungültiges Datum/)).toBeTruthy()
      view.unmount()
      const create = vi.fn((_blob: Blob) => { void _blob; return 'blob:tools' })
      vi.stubGlobal('URL', class extends globalThis.URL { static createObjectURL = create; static revokeObjectURL = vi.fn() })
      vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
      render(<App />)
      expect(screen.getByText('search_regesta')).toBeTruthy()
      chatAction('Erster Chat', 'JSON exportieren')
      const raw = await new Promise<string>((resolve) => {
        const reader = new FileReader()
        reader.onload = () => resolve(reader.result as string)
        reader.readAsText(create.mock.calls[0][0], 'UTF-8')
      })
      expect(JSON.parse(raw).chat.messages[1].activities).toEqual([activity])
    })

    it('restores and exports chronological steps alongside legacy fields', async () => {
      const chats = seed()
      const stored: { chats: Array<{ messages: Array<{ steps?: unknown }> }> } = JSON.parse(JSON.stringify({ chats }))
      const steps = [{ round: 1, reasoning: 'Gedanke', activities: [{ id: 'tool-1', toolName: 'search_regesta', status: 'success', arguments: { heft: '4' }, summary: { total: 1 } }] }]
      stored.chats[0].messages[1].steps = steps
      localStorage.setItem(storageKey, JSON.stringify({ version: 1, chats: stored.chats, activeId: chats[0].id }))
      const view = render(<App />)
      expect(screen.getByText('Schritt 1')).toBeTruthy()
      view.unmount()
      const create = vi.fn((_blob: Blob) => { void _blob; return 'blob:steps' })
      vi.stubGlobal('URL', class extends globalThis.URL { static createObjectURL = create; static revokeObjectURL = vi.fn() })
      vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
      render(<App />)
      expect(screen.getByText('Schritt 1')).toBeTruthy()
      chatAction('Erster Chat', 'JSON exportieren')
      const raw = await new Promise<string>((resolve) => {
        const reader = new FileReader()
        reader.onload = () => resolve(reader.result as string)
        reader.readAsText(create.mock.calls[0][0], 'UTF-8')
      })
      expect(JSON.parse(raw).chat.messages[1].steps).toEqual(steps)
    })

    it('restores complete messages, active selection and IDs across reloads', async () => {
      const chats = seed()
      let view = render(<App />)
      expect(screen.getByRole('button', { name: 'Zweiter Chat' }).getAttribute('aria-current')).toBe('page')
      expect(screen.getByText('Antwort Zweiter Chat')).toBeTruthy()
      const restored = vi.mocked(ChatMessage).mock.calls.map(([p]) => p.message).findLast((m) => m.id === 'chat-0002-answer')
      expect(restored).toEqual(chats[1].messages[1])
      fireEvent.click(screen.getByRole('button', { name: 'Erster Chat' }))
      await waitFor(() => expect(snapshot().activeId).toBe('chat-0001'))
      view.unmount()
      view = render(<App />)
      expect(screen.getByText('Antwort Erster Chat')).toBeTruthy()
      const fetch = stubChat(stream('Neue Antwort', []))
      send('Weiter')
      await screen.findByText('Neue Antwort')
      expect(JSON.parse(fetch.mock.calls[0][1].body).session_id).toBe(chats[0].sessionId)
      await waitFor(() => expect(snapshot().chats[0].isLoading).toBe(false))
      expect(snapshot().chats[0].messages[1]).toEqual(chats[0].messages[1])
      expect(snapshot().chats[0].createdAt).toBe(chats[0].createdAt)
      view.unmount()
    })

    it('restores pending responses and running activities as failed', () => {
      const chats = seed()
      const pending = { ...chats[1], isLoading: true, messages: [chats[1].messages[0], {
        ...chats[1].messages[1], isStreaming: true, completionStatus: undefined,
        activities: [{ id: 'pending', toolName: 'search_regesta', status: 'running' }],
      }] }
      localStorage.setItem(storageKey, JSON.stringify({ version: 1, chats: [pending], activeId: pending.id }))
      render(<App />)
      expect(screen.getByText(/Die Anfrage wurde durch das Neuladen unterbrochen/)).toBeTruthy()
      expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false)
      const restored = vi.mocked(ChatMessage).mock.calls.map(([p]) => p.message).findLast((m) => m.id === 'chat-0002-answer')!
      expect(restored.completionStatus).toBe('failed')
      expect(restored.isStreaming).toBe(false)
      expect(restored.activities?.[0].status).toBe('error')
    })

    it('confirms deletion, preserves cancellation, and selects a replacement', async () => {
      seed()
      render(<App />)
      chatAction('Erster Chat', 'Löschen')
      expect(screen.getByRole('dialog', { name: 'Chat löschen?' })).toBeTruthy()
      fireEvent.click(screen.getByRole('button', { name: 'Abbrechen' }))
      expect(screen.getByRole('button', { name: 'Erster Chat' })).toBeTruthy()
      chatAction('Erster Chat', 'Löschen')
      fireEvent.click(screen.getByRole('button', { name: 'Löschen' }))
      expect(screen.getByText('Antwort Zweiter Chat')).toBeTruthy()
      await waitFor(() => expect(snapshot().chats).toHaveLength(1))
      chatAction('Zweiter Chat', 'Löschen')
      fireEvent.click(screen.getByRole('button', { name: 'Löschen' }))
      expect(screen.queryByText('Antwort Zweiter Chat')).toBeNull()
      expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false)
      await waitFor(() => expect(snapshot().chats[0].title).toBe('Neuer Chat'))
      expect(snapshot().activeId).toBe(snapshot().chats[0].id)
    })

    it('selects another existing chat when deleting the active chat', () => {
      seed()
      render(<App />)
      chatAction('Zweiter Chat', 'Löschen')
      fireEvent.click(screen.getByRole('button', { name: 'Löschen' }))
      expect(screen.getByText('Antwort Erster Chat')).toBeTruthy()
    })

    it('does not recreate a deleted chat when its stream delivers late events', async () => {
      let controller!: ReadableStreamDefaultController<Uint8Array>
      stubChat(new Response(new ReadableStream({ start(c) { controller = c } })))
      render(<App />)
      send('Laufender Chat')
      chatAction('Laufender Chat', 'Löschen')
      fireEvent.click(screen.getByRole('button', { name: 'Löschen' }))
      await act(async () => {
        controller.enqueue(new TextEncoder().encode(sseFrame('answer_delta', { text: 'Zu spät' }) + sseFrame('done', {})))
        controller.close()
      })
      expect(screen.queryByText('Zu spät')).toBeNull()
      expect(screen.queryByRole('button', { name: 'Laufender Chat' })).toBeNull()
      await waitFor(() => expect(snapshot().chats).toHaveLength(1))
      expect(snapshot().chats[0].title).toBe('Neuer Chat')
    })

    it('rejects malformed nested message data without rendering it or overwriting storage', () => {
      const chats = seed()
      const raw = JSON.stringify({ version: 1, activeId: chats[0].id,
        chats: [{ ...chats[0], messages: [{ ...chats[0].messages[1], sources: [{ identifier: FIRST, entities: null }] }] }] })
      localStorage.setItem(storageKey, raw)
      render(<App />)
      expect(screen.getByRole('status').textContent).toContain('konnten nicht geladen')
      expect(screen.queryByText('Antwort Erster Chat')).toBeNull()
      expect(localStorage.getItem(storageKey)).toBe(raw)
    })

    it('flushes error states before reload', async () => {
      stubChat(new Response(sseFrame('error', { message: 'Dienst nicht verfügbar.' }) + sseFrame('done', {})))
      const view = render(<App />)
      send('Fehlerfrage')
      await screen.findByText(GENERIC_ERROR)
      await waitFor(() => expect(snapshot().chats[0].messages.at(-1).completionStatus).toBe('failed'))
      view.unmount()
      render(<App />)
      expect(screen.getByText(GENERIC_ERROR)).toBeTruthy()
      expect(screen.queryByText(/durch das Neuladen unterbrochen/)).toBeNull()
    })

    it.each(['{broken', '{"version":0,"chats":[]}', '{"version":1,"chats":[null],"activeId":"x"}'])('handles malformed or outdated storage: %s', async (raw) => {
      localStorage.setItem(storageKey, raw)
      stubChat(stream('Antwort ohne Speicher', []))
      render(<App />)
      expect(screen.getByRole('status').textContent).toContain('konnten nicht geladen')
      send('Trotzdem fragen')
      expect(await screen.findByText('Antwort ohne Speicher')).toBeTruthy()
      expect(localStorage.getItem(storageKey)).toBe(raw)
    })

    it.each(['SecurityError', 'QuotaExceededError'])('keeps chatting after %s without repeated write attempts', async (name) => {
      if (name === 'SecurityError') vi.mocked(localStorage.getItem).mockImplementation(() => { throw new DOMException('blocked', name) })
      vi.mocked(localStorage.setItem).mockImplementation(() => { throw new DOMException('blocked', name) })
      stubChat(stream('Erste Antwort ohne Speicher', []), stream('Zweite Antwort ohne Speicher', []))
      render(<App />)
      await waitFor(() => expect(screen.getByRole('status').textContent).toContain('nicht gespeichert'))
      send('Eins')
      await screen.findByText('Erste Antwort ohne Speicher')
      await waitFor(() => expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false))
      send('Zwei')
      await screen.findByText('Zweite Antwort ohne Speicher')
      expect(localStorage.setItem).toHaveBeenCalledTimes(name === 'SecurityError' ? 0 : 1)
    })

    it('bounds streaming writes and flushes completion', async () => {
      vi.useFakeTimers()
      let controller!: ReadableStreamDefaultController<Uint8Array>
      stubChat(new Response(new ReadableStream({ start(c) { controller = c } })))
      render(<App />)
      send('Viele Tokens')
      await act(async () => { await vi.advanceTimersByTimeAsync(0) })
      const writes = vi.mocked(localStorage.setItem).mock.calls.length
      for (let i = 0; i < 20; i++) {
        await act(async () => { controller.enqueue(new TextEncoder().encode(sseFrame('answer_delta', { text: 'a' }))) })
      }
      expect(localStorage.setItem).toHaveBeenCalledTimes(writes)
      await act(async () => { await vi.advanceTimersByTimeAsync(1000) })
      expect(localStorage.setItem).toHaveBeenCalledTimes(writes + 1)
      await act(async () => {
        controller.enqueue(new TextEncoder().encode(sseFrame('done', {})))
        controller.close()
      })
      await act(async () => { await vi.advanceTimersByTimeAsync(0) })
      expect(snapshot().chats[0].messages.at(-1).completionStatus).toBe('completed')
      expect(snapshot().chats[0].isLoading).toBe(false)
    })
  })

  describe('scrolling while streaming', () => {
    function openStream() {
      let controller!: ReadableStreamDefaultController<Uint8Array<ArrayBuffer>>
      const body = new ReadableStream<Uint8Array<ArrayBuffer>>({
        start(streamController) { controller = streamController },
      })
      const encoder = new TextEncoder()
      return {
        response: new Response(body, { headers: { 'Content-Type': 'text/event-stream' } }),
        write: (event: string, data: unknown) => controller.enqueue(encoder.encode(sseFrame(event, data))),
        close: () => controller.close(),
      }
    }

    function chatArea(container: HTMLElement) {
      const area = container.querySelector<HTMLElement>('.chat-messages')!
      const scrollTo = vi.fn()
      Object.defineProperties(area, {
        scrollHeight: { configurable: true, value: 1000 },
        clientHeight: { configurable: true, value: 300 },
        scrollTo: { configurable: true, value: scrollTo },
      })
      return {
        scrollTo,
        scrollToOffset(top: number) {
          area.scrollTop = top
          fireEvent.scroll(area)
        },
      }
    }

    it('keeps the position while the user reads further up and follows again at the end', async () => {
      const first = openStream()
      stubChat(first.response)
      const { container } = render(<App />)
      const area = chatArea(container)

      send('Erste Frage')
      first.write('reasoning_delta', { text: 'Denke nach' })
      await screen.findByText(/Denke nach/)

      area.scrollToOffset(700)
      area.scrollToOffset(100)
      area.scrollTo.mockClear()
      first.write('reasoning_delta', { text: ' über Frankfurt' })
      first.write('tool_start', { id: 't1', name: 'search_regesta' })
      first.write('answer_delta', { text: 'Teil der Antwort' })
      await screen.findByText('Teil der Antwort')
      expect(area.scrollTo).not.toHaveBeenCalled()

      fireEvent.click(screen.getByRole('button', { name: 'Zum Ende' }))
      expect(area.scrollTo).toHaveBeenCalledWith(expect.objectContaining({ top: 1000 }))

      area.scrollToOffset(690)
      area.scrollTo.mockClear()
      expect(screen.queryByRole('button', { name: 'Zum Ende' })).toBeNull()
      first.write('answer_delta', { text: ' und mehr' })
      await screen.findByText('Teil der Antwort und mehr')
      expect(area.scrollTo).toHaveBeenCalledWith(expect.objectContaining({ top: 1000 }))

      first.write('done', {})
      first.close()
      await waitFor(() => expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false))
    })

    it('stops following on the first small scroll up near the end', async () => {
      const first = openStream()
      stubChat(first.response)
      const { container } = render(<App />)
      const area = chatArea(container)

      send('Erste Frage')
      first.write('reasoning_delta', { text: 'Denke nach' })
      await screen.findByText(/Denke nach/)

      area.scrollToOffset(700)
      area.scrollToOffset(690)
      area.scrollTo.mockClear()
      first.write('reasoning_delta', { text: ' weiter' })
      await screen.findByText(/Denke nach weiter/)
      expect(area.scrollTo).not.toHaveBeenCalled()
      expect(screen.getByRole('button', { name: 'Zum Ende' })).toBeTruthy()

      first.write('done', {})
      first.close()
      await waitFor(() => expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false))
    })

    it('jumps to the end when a new question is sent', async () => {
      stubChat(stream('Erste Antwort', []), stream('Zweite Antwort', []))
      const { container } = render(<App />)
      const area = chatArea(container)

      send('Erste Frage')
      await screen.findByText('Erste Antwort')
      await waitFor(() => expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false))

      area.scrollToOffset(0)
      area.scrollTo.mockClear()
      send('Zweite Frage')
      await screen.findByText('Zweite Antwort')
      expect(area.scrollTo).toHaveBeenCalledWith(expect.objectContaining({ top: 1000 }))
    })
  })

  describe('token usage', () => {
    const preferenceKey = 'regesta-chatbot.show-token-usage'
    const usage = { input_tokens: 25461, output_tokens: 1464, llm_calls: 3 }
    const formattedUsage = '25.461 Input-Tokens · 1.464 Output-Tokens · 3 LLM-Aufrufe'

    afterEach(() => {
      vi.restoreAllMocks()
    })

    function openUsageSetting() {
      fireEvent.click(screen.getByText('Einstellungen'))
      return screen.getByRole<HTMLInputElement>('checkbox', { name: 'Token-Verbrauch anzeigen' })
    }

    function pendingStream() {
      let controller!: ReadableStreamDefaultController<Uint8Array<ArrayBuffer>>
      const body = new ReadableStream<Uint8Array<ArrayBuffer>>({
        start(streamController) { controller = streamController },
      })
      const encoder = new TextEncoder()

      return {
        response: new Response(body, { headers: { 'Content-Type': 'text/event-stream' } }),
        write: (frames: string) => controller.enqueue(encoder.encode(frames)),
        close: () => controller.close(),
        abort: () => controller.error(new DOMException('Aborted', 'AbortError')),
      }
    }

    it('keeps metadata on its originating chat and shows elapsed failure time', async () => {
      let first!: ReadableStreamDefaultController<Uint8Array>
      let second!: ReadableStreamDefaultController<Uint8Array>
      stubChat(new Response(new ReadableStream({ start(c) { first = c } })),
        new Response(new ReadableStream({ start(c) { second = c } })))
      render(<App />)
      send('Erste Frage')
      fireEvent.click(screen.getByRole('button', { name: 'Neuer Chat' }))
      send('Zweite Frage')
      await act(async () => {
        first.enqueue(new TextEncoder().encode(sseFrame('answer_delta', { text: 'Erste Antwort' }) +
          sseFrame('metadata', { model: 'model-a', duration_seconds: 12.4 }) + sseFrame('done', {})))
        first.close()
      })
      expect(screen.queryByText('12,4 s')).toBeNull()
      await act(async () => {
        second.enqueue(new TextEncoder().encode(sseFrame('error', { message: 'Dienstfehler' }) +
          sseFrame('metadata', { model: 'model-b', duration_seconds: 2.5 }) + sseFrame('done', {})))
        second.close()
      })
      expect(await screen.findByText('2,5 s')).toBeTruthy()
      fireEvent.click(screen.getByRole('button', { name: 'Erste Frage' }))
      expect(await screen.findByText('12,4 s')).toBeTruthy()
      expect(screen.queryByText('2,5 s')).toBeNull()
    })

    it('ignores malformed metadata and hides interrupted duration', async () => {
      stubChat(new Response(sseFrame('metadata', { model: '', duration_seconds: -1 }) +
        'event: metadata\ndata: broken\n\n' + sseFrame('error', { message: 'Fehler' }) + sseFrame('done', {})))
      render(<App />)
      send('Frage')
      expect(await screen.findByText(GENERIC_ERROR)).toBeTruthy()
      expect(screen.queryByText(/ · .* s$/)).toBeNull()
    })

    it('isolates concurrent chats and keeps stable backend session IDs', async () => {
      const first = pendingStream()
      const second = pendingStream()
      const fetch = stubChat(first.response, second.response, stream('Weitere Antwort', []))
      render(<App />)
      send('Erste Unterhaltung')
      const firstSession = JSON.parse(fetch.mock.calls[0][1].body).session_id
      expect(firstSession).toMatch(/^[0-9a-f-]{36}$/)

      fireEvent.click(screen.getByRole('button', { name: 'Neuer Chat' }))
      expect(screen.queryByText('Erste Unterhaltung', { selector: '.chat-messages *' })).toBeNull()
      expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false)
      send('Zweite Unterhaltung')
      const secondSession = JSON.parse(fetch.mock.calls[1][1].body).session_id
      expect(secondSession).not.toBe(firstSession)

      await act(async () => {
        first.write(sseFrame('round_start', { round: 1 }) + sseFrame('reasoning_delta', { text: 'Erste Überlegung' }) +
          sseFrame('tool_start', { id: 'tool-first', name: 'search_regesta', arguments: { heft: '4' } }) +
          sseFrame('tool_end', { id: 'tool-first', status: 'success', summary: { total: 1 } }) +
          sseFrame('sources', { sources: [source(FIRST)] }) +
          sseFrame('visualization', { visualization: { map: [], timeline: [] } }) +
          sseFrame('usage', usage) + sseFrame('answer_delta', { text: 'Erste Antwort' }) + sseFrame('done', {}))
        first.close()
      })
      expect(screen.queryByText('Erste Antwort')).toBeNull()
      expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(true)
      fireEvent.click(screen.getByRole('button', { name: 'Erste Unterhaltung' }))
      expect(await screen.findByText('Erste Antwort')).toBeTruthy()
      expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false)
      const firstMessage = vi.mocked(ChatMessage).mock.calls.map(([props]) => props.message)
        .findLast((message) => message.content === 'Erste Antwort')!
      expect(firstMessage.sources?.[0].identifier).toBe(FIRST)
      expect(firstMessage.reasoning).toBe('Erste Überlegung')
      expect(firstMessage.steps?.[0].reasoning).toBe('Erste Überlegung')
      expect(firstMessage.steps?.[0].activities[0].id).toBe('tool-first')
      expect(firstMessage.activities?.[0].status).toBe('success')
      expect(firstMessage.activities?.[0].arguments).toEqual({ heft: '4' })
      expect(firstMessage.activities?.[0].summary).toEqual({ total: 1 })
      expect(firstMessage.usage).toEqual(usage)
      expect(firstMessage.visualization).toEqual({ map: [], timeline: [] })
      expect(firstMessage.completionStatus).toBe('completed')

      await act(async () => {
        second.write(sseFrame('error', { message: 'Der Regestendienst ist derzeit nicht verfügbar.' }) + sseFrame('done', {}))
        second.close()
      })
      expect(screen.queryByText(SERVICE_ERROR)).toBeNull()
      send('Weitere Frage')
      await screen.findByText('Weitere Antwort')
      expect(JSON.parse(fetch.mock.calls[2][1].body).session_id).toBe(firstSession)
      fireEvent.click(screen.getByRole('button', { name: 'Zweite Unterhaltung' }))
      expect(await screen.findByText(SERVICE_ERROR)).toBeTruthy()
      expect(screen.queryByText('Erste Antwort')).toBeNull()
      expect(screen.queryByText('Weitere Antwort')).toBeNull()
    })

    async function waitForChatToFinish() {
      await waitFor(() => expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false))
    }

    it('shows each reply’s own usage on demand after its sources, including safe fallback replies', async () => {
      const fetch = stubChat(
        stream('Erste Antwort', [source(FIRST, { cited: true })], undefined, usage),
        stream(REJECTED, [], undefined, { input_tokens: null, output_tokens: 0, llm_calls: 1 }),
        stream('Antwort vom älteren Server', []),
      )
      render(<App />)
      const toggle = openUsageSetting()
      expect(toggle.checked).toBe(false)

      for (const [question, answer] of [
        ['Erste Frage', 'Erste Antwort'],
        ['Zweite Frage', REJECTED],
        ['Dritte Frage', 'Antwort vom älteren Server'],
      ]) {
        send(question)
        await screen.findByText(answer)
        await waitForChatToFinish()
      }
      expect(screen.queryByText(/Input-Tokens/)).toBeNull()

      fireEvent.click(toggle)
      const firstMessage = screen.getByText('Erste Antwort').closest<HTMLElement>('.message')!
      const metadata = within(firstMessage).getByText(formattedUsage)
      expect(within(firstMessage).queryByRole('group', { name: 'Quellen' })).toBeNull()
      expect(firstMessage.lastElementChild).toBe(metadata)
      const fallbackMessage = screen.getByText(REJECTED).closest<HTMLElement>('.message')!
      expect(within(fallbackMessage).queryByRole('group', { name: 'Quellen' })).toBeNull()
      expect(fallbackMessage.lastElementChild?.textContent).toBe('Unbekannt Input-Tokens · 0 Output-Tokens · 1 LLM-Aufruf')
      expect(screen.getAllByText(/Input-Tokens/)).toHaveLength(2)

      fireEvent.click(toggle)
      expect(screen.queryByText(/Input-Tokens/)).toBeNull()
      fireEvent.click(toggle)
      expect(within(firstMessage).getByText(formattedUsage)).toBeTruthy()
      expect(screen.getAllByText(/Input-Tokens/)).toHaveLength(2)
      expect(fetch.mock.calls.map(([url]) => url)).toEqual(Array(3).fill('/api/chat/stream'))
    })

    it('stores a split usage event without completing the stream before done', async () => {
      const pending = pendingStream()
      stubChat(pending.response)
      render(<App />)
      fireEvent.click(openUsageSetting())
      send('Frage mit laufender Antwort')

      const frame = sseFrame('usage', usage)
      await act(async () => {
        pending.write(sseFrame('answer_delta', { text: 'Laufende Antwort' }) + frame.slice(0, 20))
        pending.write(frame.slice(20))
      })
      const current = vi.mocked(ChatMessage).mock.calls.findLast(([props]) => props.message.content === 'Laufende Antwort')
      expect(current?.[0].message.usage).toEqual(usage)
      expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(true)
      expect(screen.queryByText(formattedUsage)).toBeNull()

      await act(async () => {
        pending.write(sseFrame('done', {}))
        pending.close()
      })
      expect(await screen.findByText(formattedUsage)).toBeTruthy()
      expect(screen.getByRole<HTMLInputElement>('textbox').disabled).toBe(false)
    })

    it('restores the saved preference on reload and defaults to off for an invalid value', () => {
      localStorage.setItem(preferenceKey, 'invalid')
      const first = render(<App />)
      const toggle = openUsageSetting()
      expect(toggle.checked).toBe(false)
      expect(document.getElementById(toggle.getAttribute('aria-describedby')!)?.textContent).toBe(
        'Zeigt den Token-Verbrauch und die Anzahl der LLM-Aufrufe unter jeder Antwort an.',
      )

      fireEvent.click(toggle)
      first.unmount()
      const second = render(<App />)
      const restored = openUsageSetting()
      expect(restored.checked).toBe(true)
      fireEvent.click(restored)
      second.unmount()
      render(<App />)
      expect(openUsageSetting().checked).toBe(false)
    })

    it('keeps the setting usable when reading or writing storage fails', async () => {
      vi.mocked(localStorage.getItem).mockImplementation(() => { throw new Error('Storage unavailable') })
      vi.mocked(localStorage.setItem).mockImplementation(() => { throw new Error('Storage unavailable') })
      const fetch = stubChat(stream('Antwort ohne Speicherzugriff', [], undefined, usage))
      render(<App />)
      const toggle = openUsageSetting()
      expect(toggle.checked).toBe(false)
      send('Frage ohne Speicherzugriff')
      await waitForChatToFinish()

      fireEvent.click(toggle)
      expect(screen.getByText(formattedUsage)).toBeTruthy()
      fireEvent.click(toggle)
      expect(screen.queryByText(formattedUsage)).toBeNull()
      expect(fetch).toHaveBeenCalledTimes(1)
      expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ message: 'Frage ohne Speicherzugriff', session_id: expect.any(String) })
    })

    it('preserves zero input tokens and independently unknown output tokens', async () => {
      stubChat(stream('Antwort mit unbekannter Ausgabe', [], undefined, {
        input_tokens: 0, output_tokens: null, llm_calls: 2,
      }))
      render(<App />)
      fireEvent.click(openUsageSetting())
      send('Frage mit teilweise unbekanntem Verbrauch')

      expect(await screen.findByText('0 Input-Tokens · Unbekannt Output-Tokens · 2 LLM-Aufrufe')).toBeTruthy()
    })

    it('ignores malformed optional frames while continuing to render the answer', async () => {
      const malformed = 'event: usage\ndata: {\n\n' +
        sseFrame('usage', { ...usage, output_tokens: '1464' }) +
        sseFrame('usage', { ...usage, llm_calls: -1 }) +
        sseFrame('usage', { output_tokens: 0, llm_calls: 1 })
      stubChat(new Response(
        sseFrame('answer_delta', { text: 'Erster ' }) + malformed +
        sseFrame('answer_delta', { text: 'und zweiter Teil' }) + sseFrame('done', {}),
        { headers: { 'Content-Type': 'text/event-stream' } },
      ))
      render(<App />)
      fireEvent.click(openUsageSetting())
      send('Frage mit fehlerhaften Metadaten')

      expect(await screen.findByText('Erster und zweiter Teil')).toBeTruthy()
      await waitForChatToFinish()
      expect(screen.queryByText(/Input-Tokens/)).toBeNull()
    })

    it('marks a partial LLM answer as failed after error and done', async () => {
      const message = 'Der KI-Dienst ist derzeit nicht verfügbar. Bitte versuche es später erneut.'
      stubChat(new Response(
        sseFrame('answer_delta', { text: 'Teilantwort' }) + sseFrame('usage', usage) +
        sseFrame('error', { message }) + sseFrame('done', {}),
      ))
      render(<App />)
      fireEvent.click(openUsageSetting())
      send('Frage mit Dienstfehler')
      expect(await screen.findByText(SERVICE_ERROR)).toBeTruthy()
      await waitForChatToFinish()
      expect(screen.queryByText(formattedUsage)).toBeNull()
    })

    it('hides usage for an error-only reply even if the stream delivers done', async () => {
      stubChat(new Response(
        sseFrame('usage', usage) + sseFrame('error', { message: 'Die Anfrage ist fehlgeschlagen.' }) + sseFrame('done', {}),
        { headers: { 'Content-Type': 'text/event-stream' } },
      ))
      render(<App />)
      fireEvent.click(openUsageSetting())
      send('Frage mit Fehler')

      expect(await screen.findByText(GENERIC_ERROR)).toBeTruthy()
      await waitForChatToFinish()
      expect(screen.queryByText(formattedUsage)).toBeNull()
    })

    it('hides received usage when an incomplete reply is cancelled', async () => {
      vi.spyOn(console, 'error').mockImplementation(() => {})
      const pending = pendingStream()
      stubChat(pending.response)
      render(<App />)
      fireEvent.click(openUsageSetting())
      send('Frage mit Abbruch')

      await act(async () => {
        pending.write(sseFrame('answer_delta', { text: 'Teilantwort' }) + sseFrame('usage', usage))
      })
      expect(await screen.findByText('Teilantwort')).toBeTruthy()
      await act(async () => pending.abort())

      expect(await screen.findByText('Die Anfrage wurde abgebrochen.')).toBeTruthy()
      await waitForChatToFinish()
      expect(screen.queryByText(formattedUsage)).toBeNull()
    })
  })

  it('associates streamed visualization pages with their own assistant message', async () => {
    const page = { total: 1, limit: 25, offset: 0, truncated: false }
    const query = { heft: '4', date_from: null, date_to: null, limit: 25, offset: 0 }
    const first: Visualization = {
      map: [{ ...page, query, without_place: 2, items: [{
        place: 'Frankfurt am Main', regesta: 19, inferred: 2,
        first_date: '1442-05-30', last_date: '1442-10-12', latitude: null, longitude: null,
      }] }],
      timeline: [],
    }
    const second: Visualization = {
      map: [],
      timeline: [{ ...page, total_regesta: 21, query: {
        ...query, group_by: 'year', place: null, entity_uuid: null, include_subentries: true,
      }, items: [{
        group: '1442', regesta: 19, source: null, start_year: 1442, end_year: 1442, uncertain: false,
      }] }],
    }
    stubChat(stream('Erste Antwort mit Kartendaten', [], first), stream('Zweite Antwort mit Zeitleistendaten', [], second))
    render(<App />)

    function latestRender(content: string) {
      return vi.mocked(ChatMessage).mock.calls.findLast(([props]) => props.message.content === content)?.[0].message
    }

    send('Frage zur Karte')
    await screen.findByText('Erste Antwort mit Kartendaten')
    await waitFor(() => {
      expect(latestRender('Erste Antwort mit Kartendaten')?.visualization).toEqual(first)
      expect((screen.getByRole('textbox') as HTMLInputElement).disabled).toBe(false)
    })
    send('Frage zur Zeitleiste')
    await screen.findByText('Zweite Antwort mit Zeitleistendaten')
    await waitFor(() => expect(latestRender('Zweite Antwort mit Zeitleistendaten')?.visualization).toEqual(second))
    expect(latestRender('Erste Antwort mit Kartendaten')?.visualization).toEqual(first)
    expect(latestRender('Erste Antwort mit Kartendaten')?.id).not.toBe(latestRender('Zweite Antwort mit Zeitleistendaten')?.id)

    const map = within(screen.getByRole('tabpanel', { name: 'Karte' }))
    expect(map.getByText('Frage zur Zeitleiste')).toBeTruthy()
    expect(map.getByText('Für diese Antwort sind keine Kartendaten verfügbar.')).toBeTruthy()
    expect(map.queryByText('Heft 4')).toBeNull()
    fireEvent.click(screen.getByRole('tab', { name: 'Zeitleiste' }))
    fireEvent.click(screen.getByRole('button', { name: 'Karte anzeigen' }))
    expect(screen.getByRole('tab', { name: 'Karte' }).getAttribute('aria-selected')).toBe('true')
    const olderMap = within(screen.getByRole('tabpanel', { name: 'Karte' }))
    expect(olderMap.getByText('Frage zur Karte')).toBeTruthy()
    expect(olderMap.getByText('Heft 4')).toBeTruthy()
    expect(olderMap.queryByText('Frage zur Zeitleiste')).toBeNull()
  })

  describe('timeline integration', () => {
    const yearly: TimelineResult = {
      total: 1, limit: 25, offset: 0, truncated: false, total_regesta: 19,
      query: {
        heft: '4', date_from: null, date_to: null, limit: 25, offset: 0,
        group_by: 'year', place: null, entity_uuid: null, include_subentries: true,
      },
      items: [{ group: '1442', regesta: 19, source: null, start_year: 1442, end_year: 1442, uncertain: false }],
    }
    const decade: TimelineResult = {
      ...yearly, total_regesta: 21,
      query: { ...yearly.query, group_by: 'decade' },
      items: [{ group: '1440er', regesta: 21, source: null, start_year: 1440, end_year: 1449, uncertain: false }],
    }
    const uncertainDecade: TimelineBucket = {
      group: 'unsicher 1440er–1450er', regesta: 1, source: null, start_year: 1440, end_year: 1459, uncertain: true,
    }

    function regest(number: number, overrides: Partial<TimelineRegest> = {}): TimelineRegest {
      return {
        identifier: `[RI XIII] H. 4 n. ${number}`, exchange_identifier: null, urn: null, url: null,
        date: null, start_date: '1442-05-30', end_date: '1442-06-02', date_uncertain: true,
        place: 'Frankfurt am Main', place_inferred: false, summary: 'Auszug aus dem Regest.', summary_truncated: true,
        ...overrides,
      }
    }

    function lookupResponse(result: TimelineResult, bucket = result.items[0], offset = 0, firstNumber = 1) {
      const limit = 10
      return Response.json({
        query: result.query, bucket, offset, limit, total: bucket.regesta, truncated: offset + limit < bucket.regesta,
        items: Array.from({ length: Math.min(limit, bucket.regesta - offset) }, (_, index) => {
          const number = firstNumber + offset + index
          return regest(number, { url: number === 1 ? URL : null })
        }),
      })
    }

    function deferLookup(fetch: ReturnType<typeof stubChat>) {
      let respond!: (response: Response) => void
      fetch.mockImplementationOnce(() => new Promise<Response>((resolve) => { respond = resolve }))
      return (response: Response) => act(async () => respond(response))
    }

    function lastLookup(fetch: ReturnType<typeof stubChat>) {
      const [path, init] = fetch.mock.calls.at(-1) as [string, RequestInit]
      expect(path).toBe('/api/timeline/regesta')
      expect(init.method).toBe('POST')
      return { body: JSON.parse(init.body as string), signal: init.signal }
    }

    let panelWidth: number
    let resize: () => void

    beforeEach(() => {
      panelWidth = 540
      vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(function (this: HTMLElement) {
        return this.closest('[hidden]') ? 0 : panelWidth
      })
      vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockImplementation(function (this: HTMLElement) {
        return this.closest('[hidden]') ? 0 : Number.parseFloat(this.style.height) || 0
      })
      vi.stubGlobal('ResizeObserver', class {
        callback: () => void
        constructor(callback: () => void) { this.callback = callback }
        observe(element: HTMLElement) {
          if (element.classList.contains('recharts-responsive-container')) resize = this.callback
        }
        disconnect() {}
      })
    })

    afterEach(() => vi.restoreAllMocks())

    function timelinePanel() {
      return within(screen.getByRole('tabpanel', { name: 'Zeitleiste' }))
    }

    it('renders streamed data for the latest answer, reopens older timelines, and clears on a new question', async () => {
      const fetch = stubChat(
        stream('Erste Antwort zur Zeitleiste', [], { map: [], timeline: [yearly] }),
        stream('Zweite Antwort zur Zeitleiste', [], { map: [], timeline: [decade] }),
        stream('Antwort ohne Zeitdaten', [], { map: [], timeline: [] }),
      )
      render(<App />)
      fireEvent.click(screen.getByRole('tab', { name: 'Zeitleiste' }))
      expect(timelinePanel().getByText('Für diese Antwort sind keine Zeitdaten verfügbar.')).toBeTruthy()
      expect(screen.queryByRole('button', { name: 'Zeitleiste anzeigen' })).toBeNull()

      send('Welche Jahre sind belegt?')
      const year = await timelinePanel().findByRole('button', { name: '1442, 19 Regesten' })
      expect(year.getAttribute('tabindex')).toBe('0')
      expect(year.getAttribute('aria-pressed')).toBe('false')
      expect(timelinePanel().getByText('Welche Jahre sind belegt?')).toBeTruthy()
      expect(fetch).toHaveBeenCalledTimes(1)

      fireEvent.click(screen.getByRole('tab', { name: 'Karte' }))
      await waitFor(() => expect((screen.getByRole('textbox') as HTMLInputElement).disabled).toBe(false))
      send('Welche Jahrzehnte sind belegt?')
      const latest = (await screen.findByText('Zweite Antwort zur Zeitleiste')).closest('.message') as HTMLElement
      await within(latest).findByRole('button', { name: 'Zeitleiste anzeigen' })

      fireEvent.click(screen.getByRole('tab', { name: 'Zeitleiste' }))
      expect(timelinePanel().getByText('Welche Jahrzehnte sind belegt?')).toBeTruthy()
      expect(timelinePanel().getByRole('button', { name: '1440er, 21 Regesten' })).toBeTruthy()
      expect(timelinePanel().queryByRole('button', { name: '1442, 19 Regesten' })).toBeNull()

      const older = screen.getByText('Erste Antwort zur Zeitleiste').closest('.message') as HTMLElement
      fireEvent.click(screen.getByRole('tab', { name: 'Karte' }))
      fireEvent.click(within(older).getByRole('button', { name: 'Zeitleiste anzeigen' }))
      expect(timelinePanel().getByText('Welche Jahre sind belegt?')).toBeTruthy()
      expect(timelinePanel().getByRole('button', { name: '1442, 19 Regesten' })).toBeTruthy()
      expect(timelinePanel().queryByText('Welche Jahrzehnte sind belegt?')).toBeNull()

      await waitFor(() => expect((screen.getByRole('textbox') as HTMLInputElement).disabled).toBe(false))
      send('Was steht im Regest?')
      expect(timelinePanel().getByText('Die Antwort wird erstellt …')).toBeTruthy()
      expect(timelinePanel().queryByRole('application')).toBeNull()
      const noTimeline = (await screen.findByText('Antwort ohne Zeitdaten')).closest('.message') as HTMLElement
      expect(await timelinePanel().findByText('Für diese Antwort sind keine Zeitdaten verfügbar.')).toBeTruthy()
      expect(timelinePanel().getByText('Was steht im Regest?')).toBeTruthy()
      expect(within(noTimeline).queryByRole('button', { name: 'Zeitleiste anzeigen' })).toBeNull()
      expect(screen.getAllByRole('button', { name: 'Zeitleiste anzeigen' })).toHaveLength(2)
      expect(fetch).toHaveBeenCalledTimes(3)
    })

    it('preserves the selected timeline result across map and source tabs and measures the visible panel', async () => {
      const fetch = stubChat(stream(`Antwort mit Karte und Zeitleiste ${FIRST}`, [source(FIRST, { cited: true })], {
        timeline: [yearly, decade],
        map: [{
          total: 1, limit: 25, offset: 0, truncated: false, without_place: 2,
          query: { heft: '4', date_from: null, date_to: null, limit: 25, offset: 0 },
          items: [{
            place: 'Frankfurt am Main', regesta: 19, inferred: 2,
            first_date: '1442-05-30', last_date: '1442-10-12', latitude: null, longitude: null,
          }],
        }],
      }))
      render(<App />)
      send('Wann und wo wurden Regesten ausgestellt?')
      const timelineAction = await screen.findByRole('button', { name: 'Zeitleiste anzeigen' })
      expect(screen.queryByRole('application', { hidden: true })).toBeNull()
      fireEvent.click(timelineAction)
      expect(timelinePanel().getByRole('application', { name: 'Regesten je Jahr' }).getAttribute('width')).toBe('540')

      const picker = timelinePanel().getByRole('combobox', { name: 'Zeitleistenergebnis' }) as HTMLSelectElement
      fireEvent.change(picker, { target: { value: '1' } })
      const chart = timelinePanel().getByRole('application', { name: 'Regesten je Jahrzehnt' })
      panelWidth = 340
      act(() => resize())
      expect(chart.getAttribute('width')).toBe('340')

      fetch.mockResolvedValueOnce(lookupResponse(decade))
      fireEvent.click(timelinePanel().getByRole('button', { name: '1440er, 21 Regesten' }))
      expect(await timelinePanel().findByText('Regesten 1–10 von 21')).toBeTruthy()

      fireEvent.click(screen.getByRole('button', { name: 'Karte anzeigen' }))
      const map = within(screen.getByRole('tabpanel', { name: 'Karte' }))
      expect(map.getByText('Wann und wo wurden Regesten ausgestellt?')).toBeTruthy()
      expect(map.getByText('Frankfurt am Main · 19 Regesten')).toBeTruthy()
      expect(screen.queryByRole('application', { hidden: true })).toBeNull()

      fireEvent.click(screen.getByRole('button', { name: `${FIRST} in Quellenansicht anzeigen` }))
      expect(within(sourcesPanel()).getByRole('heading', { name: FIRST })).toBeTruthy()
      panelWidth = 280
      fireEvent.click(screen.getByRole('tab', { name: 'Zeitleiste' }))
      expect(picker.value).toBe('1')
      expect(timelinePanel().getByRole('application', { name: 'Regesten je Jahrzehnt' }).getAttribute('width')).toBe('280')
      expect(timelinePanel().getByRole('button', { name: '1440er, 21 Regesten' }).getAttribute('aria-pressed')).toBe('true')
      expect(timelinePanel().getByText('Regesten 1–10 von 21')).toBeTruthy()
      expect(fetch).toHaveBeenCalledTimes(3)
    })

    it('sends the original yearly selection, renders Regesten, and pages independently of the aggregation', async () => {
      const result = {
        ...yearly, total: 4, limit: 17, offset: 2,
        query: { ...yearly.query, place: 'Frankfurt am Main', date_to: '1449-12-31', limit: 17, offset: 2 },
      }
      const fetch = stubChat(stream('Antwort zur Zeitgruppe', [], { map: [], timeline: [result] }))
      const deliverPage = deferLookup(fetch)
      render(<App />)
      send('Welche Regesten sind 1442 belegt?')
      fireEvent.click(await screen.findByRole('button', { name: 'Zeitleiste anzeigen' }))

      const group = timelinePanel().getByRole('button', { name: '1442, 19 Regesten' })
      fireEvent.click(group)
      expect(timelinePanel().getByText('Die Regesten werden geladen …')).toBeTruthy()
      expect(timelinePanel().getByText('Erwartete Regesten laut Zeitleiste: 19')).toBeTruthy()
      expect(group.getAttribute('aria-pressed')).toBe('true')
      expect(group.classList.contains('timeline-bar-selected')).toBe(true)
      const request = { query: result.query, bucket: result.items[0], offset: 0, limit: 10 }
      expect(lastLookup(fetch).body).toEqual(request)
      fireEvent.click(group)
      expect(fetch).toHaveBeenCalledTimes(2)

      const firstPage: TimelineLookupResponse = await lookupResponse(result).json()
      firstPage.items[1] = regest(2, { place: null, place_inferred: true })
      await deliverPage(Response.json(firstPage))
      const first = within(timelinePanel().getByRole('article', { name: '[RI XIII] H. 4 n. 1' }))
      expect(first.getByText('1442-05-30 – 1442-06-02 (unsicher)')).toBeTruthy()
      expect(first.getByText('Frankfurt am Main')).toBeTruthy()
      expect(first.getByText('Auszug aus dem Regest.')).toBeTruthy()
      expect(first.getByText('Der Text ist gekürzt.')).toBeTruthy()
      expect(first.getByRole('link').getAttribute('href')).toBe(URL)
      expect(first.queryByText('Zitiert')).toBeNull()
      const second = within(timelinePanel().getByRole('article', { name: '[RI XIII] H. 4 n. 2' }))
      expect(second.getByText('Nicht verfügbar')).toBeTruthy()
      expect(second.queryByText(/erschlossen/)).toBeNull()
      expect(second.queryByRole('link')).toBeNull()
      expect(timelinePanel().getByText('Regesten 1–10 von 19')).toBeTruthy()

      const previous = timelinePanel().getByRole<HTMLButtonElement>('button', { name: 'Vorherige Regestenseite' })
      const next = timelinePanel().getByRole<HTMLButtonElement>('button', { name: 'Nächste Regestenseite' })
      expect(previous.disabled).toBe(true)
      fetch.mockResolvedValueOnce(lookupResponse(result, result.items[0], 10))
      fireEvent.click(next)
      expect(lastLookup(fetch).body).toEqual({ ...request, offset: 10 })
      expect(await timelinePanel().findByText('Regesten 11–19 von 19')).toBeTruthy()
      expect(next.disabled).toBe(true)
      expect(previous.disabled).toBe(false)
      expect(timelinePanel().queryByRole('article', { name: '[RI XIII] H. 4 n. 1' })).toBeNull()

      fetch.mockResolvedValueOnce(lookupResponse(result))
      fireEvent.click(previous)
      expect(lastLookup(fetch).body).toEqual(request)
      expect(await timelinePanel().findByText('Regesten 1–10 von 19')).toBeTruthy()
      expect(fetch.mock.calls.map(([url]) => url)).toEqual([
        '/api/chat/stream', '/api/timeline/regesta', '/api/timeline/regesta', '/api/timeline/regesta',
      ])
    })

    it('looks up decade and uncertain decade groups by keyboard with their typed inclusive bounds', async () => {
      const result = { ...decade, items: [...decade.items, uncertainDecade] }
      const fetch = stubChat(stream('Antwort zu Jahrzehnten', [], { map: [], timeline: [yearly, result] }))
      render(<App />)
      send('Welche Jahrzehnte sind belegt?')
      fireEvent.click(await screen.findByRole('button', { name: 'Zeitleiste anzeigen' }))
      fireEvent.change(timelinePanel().getByRole('combobox', { name: 'Zeitleistenergebnis' }), { target: { value: '1' } })

      fetch.mockResolvedValueOnce(lookupResponse(result))
      fireEvent.keyDown(timelinePanel().getByRole('button', { name: '1440er, 21 Regesten' }), { key: 'Enter' })
      expect(lastLookup(fetch).body.bucket).toEqual(decade.items[0])
      expect(await timelinePanel().findByText('Regesten 1–10 von 21')).toBeTruthy()

      fetch.mockResolvedValueOnce(lookupResponse(result, result.items[0], 10))
      fireEvent.click(timelinePanel().getByRole('button', { name: 'Nächste Regestenseite' }))
      expect(await timelinePanel().findByText('Regesten 11–20 von 21')).toBeTruthy()

      fetch.mockResolvedValueOnce(lookupResponse(result, uncertainDecade))
      fireEvent.keyDown(timelinePanel().getByRole('button', { name: 'unsicher 1440er–1450er, 1 Regest' }), { key: ' ' })
      expect(lastLookup(fetch).body).toEqual({ query: result.query, bucket: uncertainDecade, offset: 0, limit: 10 })
      expect(timelinePanel().getByRole('heading', { name: 'Regesten · unsicher 1440er–1450er' })).toBeTruthy()
      expect(await timelinePanel().findByRole('article', { name: '[RI XIII] H. 4 n. 1' })).toBeTruthy()
    })

    it('aborts a superseded period request and ignores its late response', async () => {
      const other = { ...yearly.items[0], group: '1443', start_year: 1443, end_year: 1443, regesta: 1 }
      const result = { ...yearly, items: [...yearly.items, other] }
      const fetch = stubChat(stream('Antwort zu Jahren', [], { map: [], timeline: [result] }))
      const deliverOlder = deferLookup(fetch)
      fetch.mockResolvedValueOnce(lookupResponse(result, other, 0, 100))
      render(<App />)
      send('Welche Jahre sind belegt?')
      fireEvent.click(await screen.findByRole('button', { name: 'Zeitleiste anzeigen' }))
      fireEvent.click(timelinePanel().getByRole('button', { name: '1442, 19 Regesten' }))
      const older = lastLookup(fetch)

      fireEvent.click(timelinePanel().getByRole('button', { name: '1443, 1 Regest' }))
      expect(older.signal?.aborted).toBe(true)
      expect(await timelinePanel().findByRole('article', { name: '[RI XIII] H. 4 n. 100' })).toBeTruthy()
      await deliverOlder(lookupResponse(result))
      expect(timelinePanel().getByRole('heading', { name: 'Regesten · 1443' })).toBeTruthy()
      expect(timelinePanel().queryByRole('article', { name: '[RI XIII] H. 4 n. 1' })).toBeNull()
    })

    it('cancels a lookup when changing aggregation results or assistant messages', async () => {
      const fetch = stubChat(stream('Erste Antwort', [], { map: [], timeline: [yearly, decade] }))
      const deliverYear = deferLookup(fetch)
      const deliverDecade = deferLookup(fetch)
      fetch.mockResolvedValueOnce(stream('Zweite Antwort', [], { map: [], timeline: [yearly] }))
      render(<App />)
      send('Erste Frage')
      fireEvent.click(await screen.findByRole('button', { name: 'Zeitleiste anzeigen' }))
      fireEvent.click(timelinePanel().getByRole('button', { name: '1442, 19 Regesten' }))
      const year = lastLookup(fetch)
      fireEvent.change(timelinePanel().getByRole('combobox', { name: 'Zeitleistenergebnis' }), { target: { value: '1' } })
      expect(year.signal?.aborted).toBe(true)
      await deliverYear(lookupResponse(yearly))
      expect(timelinePanel().queryByRole('heading', { name: 'Regesten · 1442' })).toBeNull()

      fireEvent.click(timelinePanel().getByRole('button', { name: '1440er, 21 Regesten' }))
      const decadeLookup = lastLookup(fetch)
      await waitFor(() => expect((screen.getByRole('textbox') as HTMLInputElement).disabled).toBe(false))
      send('Zweite Frage')
      expect(decadeLookup.signal?.aborted).toBe(true)
      await timelinePanel().findByRole('button', { name: '1442, 19 Regesten' })
      await deliverDecade(lookupResponse(decade))
      expect(timelinePanel().getByText('Zweite Frage')).toBeTruthy()
      expect(timelinePanel().queryByRole('list', { name: 'Regestenliste' })).toBeNull()
    })

    it('shows an empty state for a successful lookup without matching Regesten', async () => {
      const empty = { ...yearly, items: [{ ...yearly.items[0], regesta: 0 }] }
      stubChat(stream('Antwort ohne Treffer', [], { map: [], timeline: [empty] }), lookupResponse(empty))
      render(<App />)
      send('Welche Regesten sind belegt?')
      fireEvent.click(await screen.findByRole('button', { name: 'Zeitleiste anzeigen' }))
      fireEvent.keyDown(timelinePanel().getByRole('button', { name: '1442, 0 Regesten' }), { key: 'Enter' })
      expect(await timelinePanel().findByText('Keine Regesten für diesen Zeitraum gefunden.')).toBeTruthy()
      expect(timelinePanel().queryByRole('list', { name: 'Regestenliste' })).toBeNull()
      expect(timelinePanel().getByRole<HTMLButtonElement>('button', { name: 'Nächste Regestenseite' }).disabled).toBe(true)
    })

    it('explains unavailable entity scopes without discarding the filter or making a lookup request', async () => {
      const result = { ...yearly, query: { ...yearly.query, entity_uuid: 'test-entity', include_subentries: false } }
      const fetch = stubChat(stream('Antwort mit Registerfilter', [], { map: [], timeline: [result] }))
      render(<App />)
      send('Wann wird der Eintrag erwähnt?')
      fireEvent.click(await screen.findByRole('button', { name: 'Zeitleiste anzeigen' }))
      expect(timelinePanel().getByText('Registereintrag: test-entity (ohne Unterlemmata)')).toBeTruthy()
      expect(timelinePanel().getByText(/mit Registerfilter ist die Regestensuche nach Zeitgruppe derzeit nicht verfügbar/)).toBeTruthy()
      expect(timelinePanel().getByRole('img', { name: '1442, 19 Regesten' })).toBeTruthy()
      expect(fetch).toHaveBeenCalledTimes(1)
    })

    it.each([
      [409, { code: 'count_mismatch', expected: 19, actual: 2 }, /stimmt nicht mit der Zeitgruppe überein/],
      [422, { code: 'unsupported_entity_scope' }, /Regestensuche nach Zeitgruppe derzeit nicht verfügbar/],
      [422, { code: 'candidate_limit_exceeded' }, /zu viele Regesten/],
      [422, [{ type: 'value_error', loc: ['body', 'bucket'] }], /Die Auswahl ist ungültig/],
      [502, { code: 'mcp_search_failed' }, /Der Regestenserver konnte die Suche nicht abschließen/],
      [502, { code: 'inconsistent_candidate_pages' }, /Ergebnisse der Regestensuche sind widersprüchlich/],
      [504, { code: 'lookup_timeout' }, /Die Regestensuche hat zu lange gedauert/],
      [500, null, /Die Regestensuche ist derzeit nicht verfügbar/],
    ])('shows a German lookup error for HTTP %s with detail %j', async (status, detail, message) => {
      stubChat(
        stream('Antwort mit Zeitgruppe', [], { map: [], timeline: [yearly] }),
        Response.json({ detail }, { status }),
      )
      render(<App />)
      send('Welche Jahre sind belegt?')
      fireEvent.click(await screen.findByRole('button', { name: 'Zeitleiste anzeigen' }))
      fireEvent.click(timelinePanel().getByRole('button', { name: '1442, 19 Regesten' }))
      expect((await timelinePanel().findByRole('alert')).textContent).toMatch(message)
      expect(timelinePanel().queryByRole('list', { name: 'Regestenliste' })).toBeNull()
    })

    it('recovers from a network error and rejects an incomplete success page', async () => {
      const other = { ...yearly.items[0], group: '1443', start_year: 1443, end_year: 1443, regesta: 1 }
      const result = { ...yearly, items: [...yearly.items, other] }
      const fetch = stubChat(stream('Antwort mit Zeitgruppen', [], { map: [], timeline: [result] }))
      fetch.mockRejectedValueOnce(new TypeError('Failed to fetch'))
      fetch.mockResolvedValueOnce(Response.json({
        query: result.query, bucket: other, total: 1, items: [], offset: 0, limit: 10, truncated: false,
      }))
      fetch.mockResolvedValueOnce(lookupResponse(result, other))
      render(<App />)
      send('Welche Regesten sind belegt?')
      fireEvent.click(await screen.findByRole('button', { name: 'Zeitleiste anzeigen' }))
      fireEvent.click(timelinePanel().getByRole('button', { name: '1442, 19 Regesten' }))
      expect((await timelinePanel().findByRole('alert')).textContent).toMatch(/Prüfe die Verbindung/)

      const nextPeriod = timelinePanel().getByRole('button', { name: '1443, 1 Regest' })
      fireEvent.click(nextPeriod)
      expect((await timelinePanel().findByRole('alert')).textContent).toMatch(/unvollständige oder widersprüchliche Ergebnisse/)
      expect(timelinePanel().queryByRole('list', { name: 'Regestenliste' })).toBeNull()

      fireEvent.click(nextPeriod)
      expect(await timelinePanel().findByRole('article', { name: '[RI XIII] H. 4 n. 1' })).toBeTruthy()
      expect(timelinePanel().queryByRole('alert')).toBeNull()
    })
  })

  it('renders Markdown without a source footer and keeps all sources in Quellenansicht', async () => {
    stubChat(stream(`**Belegt**\n\n- [Erster Punkt](${URL})\n- [Zweiter Punkt](https://example.test/erdacht)`, [
      source(FIRST, { cited: true, url: URL }), source(EXTRA),
    ]))
    render(<App />)
    send('Frage nach dem ersten Regest')

    const message = (await screen.findByText('Belegt')).closest('.message.assistant')!
    const emphasis = within(message as HTMLElement).getByText('Belegt')
    expect(emphasis.tagName).toBe('STRONG')
    expect(within(message as HTMLElement).getAllByRole('listitem')).toHaveLength(2)
    expect(within(message as HTMLElement).getByRole('link', { name: 'Erster Punkt' }).getAttribute('href')).toBe(URL)
    expect(within(message as HTMLElement).queryByRole('link', { name: 'Zweiter Punkt' })).toBeNull()
    expect(within(message as HTMLElement).queryByRole('group', { name: 'Quellen' })).toBeNull()
    fireEvent.click(screen.getByRole('tab', { name: 'Quellenansicht' }))
    expect(within(sourcesPanel()).getByRole('heading', { name: FIRST })).toBeTruthy()
    expect(within(sourcesPanel()).getByRole('heading', { name: EXTRA })).toBeTruthy()
  })

  it('renders streamed profile data beside RI Graph sources without making Wikidata a citation', async () => {
    stubChat(stream(`Belegt durch ${FIRST}`, [source(FIRST, { cited: true, date: '1442 August 14' })], {
      map: [], timeline: [], profile: [wikidataProfile],
    }))
    render(<App />)
    send('Frage zum Steckbrief')
    await screen.findByRole('button', { name: `${FIRST} in Quellenansicht anzeigen` })
    fireEvent.click(screen.getByRole('tab', { name: 'Steckbrief' }))

    const graph = within(screen.getByRole('region', { name: 'Daten aus dem RI-Graphen' }))
    const external = within(screen.getByRole('region', { name: 'Externe Quelle: Wikidata/Wikipedia' }))
    expect(graph.getByText(FIRST)).toBeTruthy()
    expect(external.getByRole('heading', { name: 'Kaspar Schlick' })).toBeTruthy()
    expect(external.getByRole('link', { name: 'Wikidata-Eintrag' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Q1735093 in Quellenansicht anzeigen' })).toBeNull()
    expect(screen.queryByRole('group', { name: 'Quellen' })).toBeNull()
  })

  it('opens the source tab and focuses sources from the selected answer, including older ones', async () => {
    stubChat(
      stream(`Erste Antwort ${FIRST}`, [source(FIRST, {
        cited: true,
        url: URL,
        date: '1442 Mai 30',
        start_date: '1442-05-30',
        end_date: '1442-06-02',
        place: 'Frankfurt am Main',
        text: 'Der ausführliche Regestentext',
        archival_history: { text: 'Stadtarchiv Frankfurt', truncated: false },
      }), source(EXTRA)]),
      stream(`Zweite Antwort ${SECOND}`, [source(SECOND, { cited: true, summary: 'Ein kurzer Auszug' })]),
    )
    render(<App />)
    send('Erste Frage')
    await screen.findByRole('button', { name: `${FIRST} in Quellenansicht anzeigen` })
    await waitFor(() => expect((screen.getByRole('textbox') as HTMLInputElement).disabled).toBe(false))
    send('Zweite Frage')
    fireEvent.click(await screen.findByRole('button', { name: `${SECOND} in Quellenansicht anzeigen` }))
    expect(screen.getAllByRole('tab')).toHaveLength(5)
    expect(screen.getByRole('tab', { name: 'Quellenansicht' }).getAttribute('aria-selected')).toBe('true')
    expect(document.activeElement).toBe(within(sourcesPanel()).getByRole('heading', { name: SECOND }))
    expect(within(sourcesPanel()).getByText('Ein kurzer Auszug')).toBeTruthy()
    expect(within(sourcesPanel()).queryByRole('heading', { name: FIRST })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: `${FIRST} in Quellenansicht anzeigen` }))
    const panel = within(sourcesPanel())
    expect(document.activeElement).toBe(panel.getByRole('heading', { name: FIRST }))
    expect(panel.getByRole('heading', { name: EXTRA })).toBeTruthy()
    expect(panel.queryByRole('heading', { name: SECOND })).toBeNull()
    expect(panel.getByText('1442 Mai 30 (1442-05-30 – 1442-06-02)')).toBeTruthy()
    expect(panel.getByText('Frankfurt am Main')).toBeTruthy()
    expect(panel.getByText('Der ausführliche Regestentext')).toBeTruthy()
    expect(panel.getByText('Kein Regestentext verfügbar.')).toBeTruthy()
    fireEvent.click(panel.getByText('Weitere Angaben'))
    expect(panel.getByText('Stadtarchiv Frankfurt')).toBeTruthy()
    expect(panel.getByRole('link', { name: 'Bei Regesta Imperii öffnen' }).getAttribute('href')).toBe(URL)
  })

  it('loads the full text only for the selected source and keeps its link', async () => {
    const excerpt = `${'Der Eintrag nennt Frankfurt am Main. '.repeat(16)}…`
    const fullText = `${excerpt.slice(0, -1).trimEnd()} Ende des Regests.`
    const fetch = stubChat(stream(`Antwort mit langem Regest ${FIRST}`, [source(FIRST, {
      cited: true, text: excerpt, text_truncated: true, url: URL,
    }), source(SECOND, { summary: 'Anderer Auszug', summary_truncated: true })]))
    fetch.mockResolvedValueOnce(Response.json({ text: fullText }))
    render(<App />)
    send('Frage mit langem Regest')
    fireEvent.click(await screen.findByRole('button', { name: `${FIRST} in Quellenansicht anzeigen` }))

    const card = within(within(sourcesPanel()).getByRole('article', { name: FIRST }))
    expect(await card.findByText(fullText)).toBeTruthy()
    expect(card.getByRole('button', { name: 'Weniger anzeigen' })).toBeTruthy()
    expect(card.getByRole('link', { name: 'Bei Regesta Imperii öffnen' }).getAttribute('href')).toBe(URL)
    expect(fetch).toHaveBeenCalledTimes(2)
    expect(fetch.mock.calls[1][0]).toBe(`/api/sources/regest?identifier=${encodeURIComponent(FIRST)}`)
  })

  it('loads one source on demand when the source tab was opened without a selection', async () => {
    const fetch = stubChat(stream('Antwort', [
      source(FIRST, { cited: true, text: 'Gekürzter Text…', text_truncated: true, url: URL }),
      source(SECOND, { summary: 'Anderer Auszug…', summary_truncated: true }),
    ]))
    fetch.mockResolvedValueOnce(Response.json({ text: 'Vollständiger Text aus Neo4j.' }))
    render(<App />)
    send('Frage')
    await screen.findByText('Antwort')
    fireEvent.click(screen.getByRole('tab', { name: 'Quellenansicht' }))

    const card = within(within(sourcesPanel()).getByRole('article', { name: FIRST }))
    expect(card.queryByText('Der verfügbare Text ist gekürzt.')).toBeNull()
    expect(card.getByText('Gekürzter Text…')).toBeTruthy()
    expect(fetch).toHaveBeenCalledTimes(1)
    fireEvent.click(card.getByRole('button', { name: 'Mehr anzeigen' }))
    expect(await card.findByText('Vollständiger Text aus Neo4j.')).toBeTruthy()
    expect(card.getByRole('button', { name: 'Weniger anzeigen' }).getAttribute('aria-expanded')).toBe('true')
    expect(card.getByRole('link', { name: 'Bei Regesta Imperii öffnen' }).getAttribute('href')).toBe(URL)
    expect(fetch).toHaveBeenCalledTimes(2)
    expect(fetch.mock.calls[1][0]).toBe(`/api/sources/regest?identifier=${encodeURIComponent(FIRST)}`)
    fireEvent.click(card.getByRole('button', { name: 'Weniger anzeigen' }))
    expect(card.getByText('Gekürzter Text…')).toBeTruthy()
    expect(card.getByRole('button', { name: 'Mehr anzeigen' }).getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(card.getByRole('button', { name: 'Mehr anzeigen' }))
    expect(card.getByText('Vollständiger Text aus Neo4j.')).toBeTruthy()
    expect(fetch).toHaveBeenCalledTimes(2)
  })

  it('keeps the excerpt on loading failure and retries when expanded again', async () => {
    const fetch = stubChat(stream('Antwort', [source(FIRST, {
      text: 'Vorhandener Auszug…', text_truncated: true, url: URL,
    })]))
    fetch.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    fetch.mockResolvedValueOnce(Response.json({ text: 'Volltext nach erneutem Versuch.' }))
    render(<App />)
    send('Frage')
    await screen.findByText('Antwort')
    fireEvent.click(screen.getByRole('tab', { name: 'Quellenansicht' }))
    const card = within(within(sourcesPanel()).getByRole('article', { name: FIRST }))
    fireEvent.click(card.getByRole('button', { name: 'Mehr anzeigen' }))
    expect(await card.findByText('Volltext konnte nicht geladen werden.')).toBeTruthy()
    expect(card.getByText('Vorhandener Auszug…')).toBeTruthy()
    fireEvent.click(card.getByRole('button', { name: 'Weniger anzeigen' }))
    fireEvent.click(card.getByRole('button', { name: 'Mehr anzeigen' }))
    expect(await card.findByText('Volltext nach erneutem Versuch.')).toBeTruthy()
    expect(fetch).toHaveBeenCalledTimes(3)
  })

  it('keeps the original link and explains when no full text exists locally', async () => {
    const fetch = stubChat(stream(`Antwort ${FIRST}`, [source(FIRST, {
      cited: true, text: 'Vorhandener Auszug…', text_truncated: true, url: URL,
    })]))
    fetch.mockResolvedValueOnce(Response.json({ text: null }))
    render(<App />)
    send('Frage')
    fireEvent.click(await screen.findByRole('button', { name: `${FIRST} in Quellenansicht anzeigen` }))
    const card = within(within(sourcesPanel()).getByRole('article', { name: FIRST }))
    expect(await card.findByText('Volltext in der lokalen Quelle nicht verfügbar.')).toBeTruthy()
    expect(card.getByText('Vorhandener Auszug…')).toBeTruthy()
    expect(card.getByRole('link', { name: 'Bei Regesta Imperii öffnen' }).getAttribute('href')).toBe(URL)
    fireEvent.click(card.getByRole('button', { name: 'Weniger anzeigen' }))
    fireEvent.click(card.getByRole('button', { name: 'Mehr anzeigen' }))
    expect(card.getByText('Volltext in der lokalen Quelle nicht verfügbar.')).toBeTruthy()
    expect(fetch).toHaveBeenCalledTimes(2)
  })

  it('collapses cards independently and reopens the selected one from chat', async () => {
    stubChat(stream(`Antwort mit zwei Regesten ${FIRST}`, [
      source(FIRST, { cited: true, date: '1442 Mai 30', place: 'Frankfurt am Main', url: URL, text: 'Kurzer Text', text_truncated: false }),
      source(SECOND),
    ]))
    render(<App />)
    send('Frage mit zwei Regesten')
    const firstChip = await screen.findByRole('button', { name: `${FIRST} in Quellenansicht anzeigen` })
    fireEvent.click(firstChip)

    const panel = within(sourcesPanel())
    const first = within(panel.getByRole('article', { name: FIRST }))
    const second = within(panel.getByRole('article', { name: SECOND }))
    const firstSummary = first.getByText('Regestdetails')
    const secondSummary = second.getByText('Regestdetails')
    const firstDetails = firstSummary.closest('details')!
    const secondDetails = secondSummary.closest('details')!
    expect(first.queryByRole('button', { name: 'Mehr anzeigen' })).toBeNull()
    expect(second.getByText('Kein Regestentext verfügbar.')).toBeTruthy()

    fireEvent.click(firstSummary)
    expect(firstDetails.open).toBe(false)
    expect(secondDetails.open).toBe(true)
    expect(first.getByText('1442 Mai 30')).toBeTruthy()
    expect(first.getByText('Frankfurt am Main')).toBeTruthy()
    expect(first.getByRole('link', { name: 'Bei Regesta Imperii öffnen' })).toBeTruthy()
    expect(first.getByText('Zitiert')).toBeTruthy()
    expect(second.getByText('Abgerufen')).toBeTruthy()

    fireEvent.click(secondSummary)
    fireEvent.click(screen.getByRole('button', { name: `${FIRST} in Quellenansicht anzeigen` }))
    await waitFor(() => expect(within(panel.getByRole('article', { name: FIRST })).getByText('Regestdetails').closest('details')?.open).toBe(true))
    expect(within(panel.getByRole('article', { name: SECOND })).getByText('Regestdetails').closest('details')?.open).toBe(false)
    expect(document.activeElement).toBe(within(panel.getByRole('article', { name: FIRST })).getByRole('heading', { name: FIRST }))
  })

  it('shows every retrieved source in the right-hand view without a message footer', async () => {
    const retrieved = Array.from({ length: 7 }, (_, index) => source(`Chmel n. ${index + 1}`))
    const lastIdentifier = retrieved[6].identifier
    stubChat(stream('Antwort mit vielen Quellen', [...retrieved, source(FIRST, { cited: true })]))
    render(<App />)
    send('Frage mit vielen Quellen')

    await screen.findByText('Antwort mit vielen Quellen')
    expect(screen.queryByRole('group', { name: 'Quellen' })).toBeNull()
    fireEvent.click(screen.getByRole('tab', { name: 'Quellenansicht' }))
    const panel = within(sourcesPanel())
    expect(panel.getAllByRole('article')).toHaveLength(8)
    expect(panel.getByRole('heading', { name: FIRST })).toBeTruthy()
    expect(panel.getByRole('heading', { name: lastIdentifier })).toBeTruthy()
    expect(within(panel.getByRole('article', { name: lastIdentifier })).getByText('Abgerufen')).toBeTruthy()
  })

  it('shows a German empty state when sources are unavailable', () => {
    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Quellenansicht' }))
    expect(within(sourcesPanel()).getByText('Für diese Antwort sind keine Quellen verfügbar.')).toBeTruthy()
    expect(screen.queryByRole('group', { name: 'Quellen' })).toBeNull()
  })

  it('shows a rejection with only actual, uncited sources', async () => {
    stubChat(stream(REJECTED, [source(FIRST, { url: URL })]))
    render(<App />)
    send('Ist dieses Regest belegt?')
    expect(await screen.findByText(REJECTED)).toBeTruthy()
    expect(screen.queryByRole('group', { name: 'Quellen' })).toBeNull()
    expect(screen.queryByText(INVENTED)).toBeNull()
    fireEvent.click(screen.getByRole('tab', { name: 'Quellenansicht' }))
    expect(within(sourcesPanel()).getByText('Abgerufen')).toBeTruthy()
    expect(within(sourcesPanel()).getByRole('heading', { name: FIRST })).toBeTruthy()
    expect(within(sourcesPanel()).queryByRole('heading', { name: INVENTED })).toBeNull()
  })

  it('opens the clicked network UUID in Steckbrief without assigning unrelated Wikidata data', async () => {
    const secondNetwork = { ...personNetwork, nodes: personNetwork.nodes.map((node) =>
      node.uuid === 'person-b' ? { ...node, pagerank: 0.99 } : node) }
    stubChat(stream('Personen im Netzwerk', [], {
      map: [], timeline: [], network: [personNetwork, secondNetwork], profile: [wikidataProfile],
    }))
    render(<App />)
    send('Zeige das Personennetzwerk')
    await screen.findByText('Personen im Netzwerk')
    fireEvent.click(screen.getByRole('tab', { name: 'Personennetzwerk' }))
    const network = within(screen.getByRole('tabpanel', { name: 'Personennetzwerk' }))
    fireEvent.change(network.getByRole('combobox', { name: 'Netzwerkergebnis' }), { target: { value: '1' } })
    expect(network.getByText(/2 von 2 Personen/)).toBeTruthy()
    fireEvent.click(network.getByRole('button', { name: /person-b/ }))
    expect(screen.getByRole('tab', { name: 'Steckbrief' }).getAttribute('aria-selected')).toBe('true')
    const profile = within(screen.getByRole('tabpanel', { name: 'Steckbrief' }))
    expect(profile.getByText('person-b')).toBeTruthy()
    expect(profile.getByText('0.99')).toBeTruthy()
    expect(profile.getByText('Keine externen Steckbriefdaten verfügbar.')).toBeTruthy()
    expect(profile.queryByRole('link', { name: 'Wikidata-Eintrag' })).toBeNull()
  })
})
