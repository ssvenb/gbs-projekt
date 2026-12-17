import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { TimelineBucket, TimelineResult } from '../../types/visualization'
import { TimelineView } from './TimelineView'

const year: TimelineBucket = {
  group: '1442', regesta: 19, source: null, start_year: 1442, end_year: 1442, uncertain: false,
}
const decade: TimelineBucket = {
  group: '1440er', regesta: 21, source: null, start_year: 1440, end_year: 1449, uncertain: false,
}
const uncertainDecade: TimelineBucket = {
  group: 'unsicher 1440er–1450er', regesta: 1, source: null, start_year: 1440, end_year: 1459, uncertain: true,
}

function page(items: TimelineBucket[], overrides: Partial<TimelineResult> = {}): TimelineResult {
  return {
    total: items.length, offset: 0, limit: 25, truncated: false, total_regesta: 27,
    query: {
      group_by: 'year', heft: '4', date_from: null, date_to: null, place: null, entity_uuid: null,
      include_subentries: true, limit: 25, offset: 0,
    },
    items, ...overrides,
  }
}

describe('timeline chart', () => {
  let chartWidth: number
  let resizeChart: () => void

  beforeEach(() => {
    chartWidth = 540
    // Let Recharts measure the viewport and draw its real SVG without browser layout.
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => chartWidth)
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockImplementation(function (this: HTMLElement) {
      return Number.parseFloat(this.style.height) || 0
    })
    vi.stubGlobal('ResizeObserver', class {
      callback: () => void
      constructor(callback: () => void) { this.callback = callback }
      observe(element: HTMLElement) {
        if (element.classList.contains('recharts-responsive-container')) resizeChart = this.callback
      }
      disconnect() {}
    })
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('plots the returned years in order with proportional bars and an integer count axis', () => {
    const later = { ...year, group: '1445', regesta: 2, start_year: 1445, end_year: 1445 }
    render(<TimelineView data={[page([year, later])]} />)

    expect(screen.getByText('Jahr · Heft 4')).toBeTruthy()
    const chart = screen.getByRole('application', { name: 'Regesten je Jahr' })
    const bars = within(chart).getAllByRole('img')
    expect(bars.map((bar) => bar.getAttribute('aria-label'))).toEqual(['1442, 19 Regesten', '1445, 2 Regesten'])
    expect(Number(bars[0].getAttribute('width')) / Number(bars[1].getAttribute('width'))).toBeCloseTo(19 / 2)
    const ticks = [...chart.querySelectorAll('.recharts-xAxis-tick-labels .recharts-cartesian-axis-tick-value')]
    expect(ticks.length).toBeGreaterThan(1)
    expect(ticks.every((tick) => /^\d+$/.test(tick.textContent))).toBe(true)

    chartWidth = 280
    act(() => resizeChart())
    expect(chart.getAttribute('width')).toBe('280')
    expect(within(chart).getAllByRole('img')).toHaveLength(2)
  })

  it('distinguishes uncertain decade ranges with a split label and a German tooltip', async () => {
    const result = page([decade, uncertainDecade])
    result.query.group_by = 'decade'
    render(<TimelineView data={[result]} />)

    expect(screen.getByText('Jahrzehnt · Heft 4')).toBeTruthy()
    const chart = screen.getByRole('application', { name: 'Regesten je Jahrzehnt' })
    const ordinary = within(chart).getByRole('img', { name: '1440er, 21 Regesten' })
    const uncertain = within(chart).getByRole('img', { name: 'unsicher 1440er–1450er, 1 Regest' })
    expect(ordinary.classList.contains('timeline-bar-uncertain')).toBe(false)
    expect(uncertain.classList.contains('timeline-bar-uncertain')).toBe(true)
    expect(within(chart).getByText('1440er–1450er').parentElement?.textContent).toBe(uncertainDecade.group)

    fireEvent.focus(chart)
    expect(within(await screen.findByRole('status')).getByText('Einer Zeitgruppe zugeordnet')).toBeTruthy()
    fireEvent.keyDown(chart, { key: 'ArrowLeft' })
    const tooltip = within(screen.getByRole('status'))
    expect(await tooltip.findByText(uncertainDecade.group)).toBeTruthy()
    expect(tooltip.getByText('1 Regest')).toBeTruthy()
    expect(tooltip.getByText('Unsicher: Datierung über mehrere Zeitgruppen')).toBeTruthy()
  })

  it('switches between separate results and displays the selected original query filters', () => {
    const first = page([year])
    const second = page([decade], {
      query: {
        ...first.query, group_by: 'decade', heft: '6', date_from: '1440-01-01', date_to: '1449-12-31',
        place: 'Frankfurt am Main', entity_uuid: 'test-entity', role: 'empfaenger', include_subentries: false,
      },
    })
    render(<TimelineView data={[first, second]} />)

    const picker = screen.getByRole('combobox', { name: 'Zeitleistenergebnis' })
    expect(within(picker).getAllByRole('option')).toHaveLength(2)
    expect(screen.getAllByRole('img')).toHaveLength(1)
    fireEvent.change(picker, { target: { value: '1' } })

    expect(screen.getByText('Jahrzehnt · Heft 6')).toBeTruthy()
    expect(screen.getByText('Abfragezeitraum: 1440-01-01 bis 1449-12-31')).toBeTruthy()
    expect(screen.getByText('Ausstellungsort: Frankfurt am Main')).toBeTruthy()
    expect(screen.getByText('Registereintrag: test-entity (ohne Unterlemmata)')).toBeTruthy()
    expect(screen.getByText('Rolle: empfaenger')).toBeTruthy()
    expect(screen.queryByRole('img', { name: '1442, 19 Regesten' })).toBeNull()
    expect(screen.getByRole('img', { name: '1440er, 21 Regesten' })).toBeTruthy()
  })

  it('marks a partial first or last page and keeps the query total separate from the page sum', () => {
    const first = page([year], { total: 3, limit: 1, truncated: true, total_regesta: 41 })
    const last = page([year], { total: 3, offset: 2, limit: 1, total_regesta: 41 })
    render(<TimelineView data={[first, last]} />)

    expect(screen.getByText('Teilseite · Zeitgruppen 1 von 3')).toBeTruthy()
    expect(screen.getByText('Regesten gesamt (Abfrage)').nextElementSibling?.textContent).toBe('41')
    expect(screen.getByText('Regesten in angezeigten Zeitgruppen').nextElementSibling?.textContent).toBe('19')
    expect(screen.getByText(/Die Gesamtzahl kann Regesten ohne vollständige Datumsgrenzen enthalten/)).toBeTruthy()
    expect(screen.queryByText('22')).toBeNull()

    fireEvent.change(screen.getByRole('combobox', { name: 'Zeitleistenergebnis' }), { target: { value: '1' } })
    expect(screen.getByText('Teilseite · Zeitgruppen 3 von 3')).toBeTruthy()
  })

  it('shows German empty states for no results and for a result with no temporal groups', () => {
    const { rerender } = render(<TimelineView data={[]} />)
    expect(screen.getByText('Für diese Antwort sind keine Zeitdaten verfügbar.')).toBeTruthy()
    expect(screen.queryByRole('combobox')).toBeNull()

    rerender(<TimelineView data={[page([], { total_regesta: 5 })]} />)
    expect(screen.getByText('Auf dieser Ergebnisseite sind keine Zeitgruppen verfügbar.')).toBeTruthy()
    expect(screen.getByText('Regesten gesamt (Abfrage)').nextElementSibling?.textContent).toBe('5')
    expect(screen.getByText('Regesten in angezeigten Zeitgruppen').nextElementSibling?.textContent).toBe('0')
    expect(screen.queryByRole('application')).toBeNull()
  })

  it('passes the original scope and exact bucket to the optional selection callback', () => {
    const result = page([decade, uncertainDecade])
    result.query.group_by = 'decade'
    const onGroupSelect = vi.fn()
    render(<TimelineView data={[result]} onGroupSelect={onGroupSelect} />)

    fireEvent.click(screen.getByRole('button', { name: 'unsicher 1440er–1450er, 1 Regest' }))
    fireEvent.keyDown(screen.getByRole('button', { name: '1440er, 21 Regesten' }), { key: 'Enter' })
    expect(onGroupSelect.mock.calls).toEqual([
      [{ query: result.query, bucket: uncertainDecade }],
      [{ query: result.query, bucket: decade }],
    ])
  })
})
