import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { ChatMessage } from './components/ChatMessage'
import type { Source } from './types/source'
import type { StreamEvent } from './types/stream'
import type { TimelineResult, Visualization } from './types/visualization'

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

function stream(answer: string, sources: Source[], visualization?: Visualization): Response {
  const events: StreamEvent[] = [
    { event: 'answer_delta', data: { text: answer } },
    { event: 'sources', data: { sources } },
  ]
  if (visualization) events.push({ event: 'visualization', data: { visualization } })
  events.push({ event: 'done', data: {} })

  const frames = events.map((event) => (
    `event: ${event.event}\ndata: ${JSON.stringify(event.data)}\n\n`
  )).join('')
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
    vi.mocked(ChatMessage).mockClear()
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
      const year = await timelinePanel().findByRole('img', { name: '1442, 19 Regesten' })
      expect(year.getAttribute('tabindex')).toBeNull()
      expect(timelinePanel().getByText('Welche Jahre sind belegt?')).toBeTruthy()
      expect(timelinePanel().queryByRole('button', { name: /1442/ })).toBeNull()

      fireEvent.click(screen.getByRole('tab', { name: 'Karte' }))
      await waitFor(() => expect((screen.getByRole('textbox') as HTMLInputElement).disabled).toBe(false))
      send('Welche Jahrzehnte sind belegt?')
      const latest = (await screen.findByText('Zweite Antwort zur Zeitleiste')).closest('.message') as HTMLElement
      await within(latest).findByRole('button', { name: 'Zeitleiste anzeigen' })

      fireEvent.click(screen.getByRole('tab', { name: 'Zeitleiste' }))
      expect(timelinePanel().getByText('Welche Jahrzehnte sind belegt?')).toBeTruthy()
      expect(timelinePanel().getByRole('img', { name: '1440er, 21 Regesten' })).toBeTruthy()
      expect(timelinePanel().queryByRole('img', { name: '1442, 19 Regesten' })).toBeNull()

      const older = screen.getByText('Erste Antwort zur Zeitleiste').closest('.message') as HTMLElement
      fireEvent.click(screen.getByRole('tab', { name: 'Karte' }))
      fireEvent.click(within(older).getByRole('button', { name: 'Zeitleiste anzeigen' }))
      expect(timelinePanel().getByText('Welche Jahre sind belegt?')).toBeTruthy()
      expect(timelinePanel().getByRole('img', { name: '1442, 19 Regesten' })).toBeTruthy()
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
      const fetch = stubChat(stream('Antwort mit Karte und Zeitleiste', [source(FIRST, { cited: true })], {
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

      fireEvent.click(screen.getByRole('button', { name: 'Karte anzeigen' }))
      const map = within(screen.getByRole('tabpanel', { name: 'Karte' }))
      expect(map.getByText('Wann und wo wurden Regesten ausgestellt?')).toBeTruthy()
      expect(map.getByText('Frankfurt am Main · 19 Regesten')).toBeTruthy()
      expect(screen.queryByRole('application', { hidden: true })).toBeNull()

      fireEvent.click(screen.getByRole('button', { name: FIRST }))
      expect(within(sourcesPanel()).getByRole('heading', { name: FIRST })).toBeTruthy()
      panelWidth = 280
      fireEvent.click(screen.getByRole('tab', { name: 'Zeitleiste' }))
      expect(picker.value).toBe('1')
      expect(timelinePanel().getByRole('application', { name: 'Regesten je Jahrzehnt' }).getAttribute('width')).toBe('280')
      expect(timelinePanel().getByRole('img', { name: '1440er, 21 Regesten' })).toBeTruthy()
      expect(fetch).toHaveBeenCalledTimes(1)
    })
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
