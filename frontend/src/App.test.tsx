import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { Source } from './types/source'
import type { StreamEvent } from './types/stream'

const FIRST = '[RI XIII] H. 4 n. 41'
const SECOND = 'Chmel n. 558'
const EXTRA = '[RI XIII] Suppl. 1 n. 147a'
const INVENTED = '[RI XIII] H. 4 n. 99999'
const REJECTED = 'Die Antwort konnte nicht ausgegeben werden, da sie nicht belegte Regestennummern enthält.'
const URL = 'https://www.regesta-imperii.de/id/1442-05-30_1_0_13_0_0_558_558'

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

function stream(answer: string, sources: Source[]): Response {
  const events: StreamEvent[] = [
    { event: 'answer_delta', data: { text: answer } },
    { event: 'sources', data: { sources } },
    { event: 'done', data: {} },
  ]
  return new Response(events.map((event) => (
    `event: ${event.event}\ndata: ${JSON.stringify(event.data)}\n\n`
  )).join(''), { headers: { 'Content-Type': 'text/event-stream' } })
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
  vi.stubGlobal('fetch', fetch)
  return fetch
}

describe('chat sources', () => {
  beforeEach(() => {
    Object.defineProperties(Element.prototype, {
      scrollTo: { configurable: true, value: vi.fn() },
      scrollIntoView: { configurable: true, value: vi.fn() },
    })
  })

  afterEach(() => {
    cleanup()
    Reflect.deleteProperty(Element.prototype, 'scrollTo')
    Reflect.deleteProperty(Element.prototype, 'scrollIntoView')
    vi.unstubAllGlobals()
  })

  it('renders Markdown and the compact source list below the assistant answer', async () => {
    stubChat(stream(`**Belegt**\n\n- [Erster Punkt](${URL})\n- [Zweiter Punkt](https://example.test/erdacht)`, [
      source(FIRST, { cited: true, url: URL }), source(EXTRA),
    ]))
    render(<App />)
    send('Frage nach dem ersten Regest')

    const list = await screen.findByRole('group', { name: 'Quellen' })
    const message = list.closest('.message.assistant')!
    const emphasis = within(message as HTMLElement).getByText('Belegt')
    expect(emphasis.tagName).toBe('STRONG')
    expect(within(message as HTMLElement).getAllByRole('listitem')).toHaveLength(2)
    expect(within(message as HTMLElement).getByRole('link', { name: 'Erster Punkt' }).getAttribute('href')).toBe(URL)
    expect(within(message as HTMLElement).queryByRole('link', { name: 'Zweiter Punkt' })).toBeNull()
    expect(emphasis.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(within(list).getByRole('button', { name: FIRST })).toBeTruthy()
    expect(within(list).getByText('Zitiert')).toBeTruthy()
    expect(within(list).getByText('Zusätzlich abgerufen')).toBeTruthy()
    expect(within(list).getByRole('link').getAttribute('href')).toBe(URL)
  })

  it('opens the source tab and focuses sources from the selected answer, including older ones', async () => {
    stubChat(
      stream('Erste Antwort', [source(FIRST, {
        cited: true,
        url: URL,
        date: '1442 Mai 30',
        start_date: '1442-05-30',
        end_date: '1442-06-02',
        place: 'Frankfurt am Main',
        text: 'Der ausführliche Regestentext',
        archival_history: { text: 'Stadtarchiv Frankfurt', truncated: false },
      }), source(EXTRA)]),
      stream('Zweite Antwort', [source(SECOND, { cited: true, summary: 'Ein kurzer Auszug' })]),
    )
    render(<App />)
    send('Erste Frage')
    await screen.findByRole('button', { name: FIRST })
    await waitFor(() => expect((screen.getByRole('textbox') as HTMLInputElement).disabled).toBe(false))
    send('Zweite Frage')
    fireEvent.click(await screen.findByRole('button', { name: SECOND }))
    expect(screen.getAllByRole('tab')).toHaveLength(5)
    expect(screen.getByRole('tab', { name: 'Quellenansicht' }).getAttribute('aria-selected')).toBe('true')
    expect(document.activeElement).toBe(within(sourcesPanel()).getByRole('heading', { name: SECOND }))
    expect(within(sourcesPanel()).getByText('Ein kurzer Auszug')).toBeTruthy()
    expect(within(sourcesPanel()).queryByRole('heading', { name: FIRST })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: FIRST }))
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

  it('shows a preview and toggles only the text already supplied by MCP', async () => {
    const text = `${'Der Eintrag nennt Frankfurt am Main. '.repeat(16)}Ende des Auszugs.`
    const fetch = stubChat(stream('Antwort mit langem Regest', [source(FIRST, {
      cited: true, text, text_truncated: true, url: URL,
    })]))
    render(<App />)
    send('Frage mit langem Regest')
    fireEvent.click(await screen.findByRole('button', { name: FIRST }))

    const card = within(within(sourcesPanel()).getByRole('article', { name: FIRST }))
    const toggle = card.getByRole('button', { name: 'Mehr anzeigen' })
    const textBlock = document.getElementById(toggle.getAttribute('aria-controls')!)
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    expect(textBlock?.textContent?.length).toBeLessThan(text.length)
    expect(textBlock?.textContent).toMatch(/…$/)
    expect(card.getByText('Der Text ist gekürzt.')).toBeTruthy()

    fireEvent.click(toggle)
    expect(card.getByRole('button', { name: 'Weniger anzeigen' }).getAttribute('aria-expanded')).toBe('true')
    expect(textBlock?.textContent).toBe(text)
    expect(card.getByText('Der Text ist gekürzt.')).toBeTruthy()
    expect(card.getByRole('link', { name: 'Bei Regesta Imperii öffnen' }).getAttribute('href')).toBe(URL)

    fireEvent.click(toggle)
    expect(textBlock?.textContent).toMatch(/…$/)
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('collapses cards independently and reopens the selected one from chat', async () => {
    stubChat(stream('Antwort mit zwei Regesten', [
      source(FIRST, { cited: true, date: '1442 Mai 30', place: 'Frankfurt am Main', url: URL, text: 'Kurzer Text' }),
      source(SECOND),
    ]))
    render(<App />)
    send('Frage mit zwei Regesten')
    const firstChip = await screen.findByRole('button', { name: FIRST })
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
    fireEvent.click(firstChip)
    expect(firstDetails.open).toBe(true)
    expect(secondDetails.open).toBe(false)
    expect(document.activeElement).toBe(first.getByRole('heading', { name: FIRST }))
  })

  it('keeps long source lists compact and opens a source revealed from the chat', async () => {
    const retrieved = Array.from({ length: 7 }, (_, index) => source(`Chmel n. ${index + 1}`))
    const lastIdentifier = retrieved[6].identifier
    stubChat(stream('Antwort mit vielen Quellen', [...retrieved, source(FIRST, { cited: true })]))
    render(<App />)
    send('Frage mit vielen Quellen')

    const list = within(await screen.findByRole('group', { name: 'Quellen' }))
    const toggle = list.getByRole('button', { name: '2 weitere Quellen anzeigen' })
    expect(list.getAllByRole('button')).toHaveLength(7)
    expect(list.getByRole('button', { name: FIRST })).toBeTruthy()
    expect(list.queryByRole('button', { name: lastIdentifier })).toBeNull()

    fireEvent.click(toggle)
    expect(toggle.getAttribute('aria-expanded')).toBe('true')
    fireEvent.click(list.getByRole('button', { name: lastIdentifier }))
    const heading = within(sourcesPanel()).getByRole('heading', { name: lastIdentifier })
    expect(document.activeElement).toBe(heading)

    fireEvent.click(list.getByRole('button', { name: 'Weniger Quellen anzeigen' }))
    expect(list.queryByRole('button', { name: lastIdentifier })).toBeNull()
    expect(heading.closest('article')?.getAttribute('data-selected')).toBe('true')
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
    const list = await screen.findByRole('group', { name: 'Quellen' })
    expect(within(list).getByText('Abgerufen')).toBeTruthy()
    expect(within(list).queryByText('Zitiert')).toBeNull()
    expect(screen.queryByText(INVENTED)).toBeNull()
    fireEvent.click(within(list).getByRole('button', { name: FIRST }))
    expect(within(sourcesPanel()).getByText('Abgerufen')).toBeTruthy()
    expect(within(sourcesPanel()).queryByRole('heading', { name: INVENTED })).toBeNull()
  })
})
