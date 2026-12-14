import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ItineraryPlace, ItineraryResult } from '../../types/visualization'
import { MapView } from './MapView'

const map = vi.hoisted(() => ({
  getContainer: vi.fn(),
  fitBounds: vi.fn(),
  setView: vi.fn(),
  invalidateSize: vi.fn(),
}))

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }: { children: ReactNode }) => <div data-testid="map">{children}</div>,
  CircleMarker: ({ center, radius, children }: { center: [number, number]; radius: number; children: ReactNode }) => (
    <div data-testid="marker" data-center={center.join(',')} data-radius={radius}>{children}</div>
  ),
  Popup: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  TileLayer: () => null,
  ZoomControl: () => null,
  useMap: () => map,
}))

const frankfurt: ItineraryPlace = {
  place: 'Frankfurt am Main', regesta: 16, inferred: 2,
  first_date: '1442-05-30', last_date: '1442-10-12', latitude: 50.11, longitude: 8.68,
}
const graz: ItineraryPlace = {
  place: 'Graz', regesta: 4, inferred: 0,
  first_date: null, last_date: null, latitude: 47.07, longitude: 15.44,
}
const missing: ItineraryPlace = { ...graz, place: 'Ort ohne Koordinaten', regesta: 3, longitude: null }

function page(items: ItineraryPlace[], overrides: Partial<ItineraryResult> = {}): ItineraryResult {
  return {
    total: items.length, offset: 0, limit: 25, truncated: false, without_place: 5,
    query: { heft: '4', date_from: null, date_to: null, limit: 25, offset: 0 },
    items, ...overrides,
  }
}

describe('itinerary map', () => {
  let resize: () => void

  beforeEach(() => {
    const container = document.createElement('div')
    Object.defineProperties(container, { clientWidth: { value: 500 }, clientHeight: { value: 400 } })
    map.getContainer.mockReturnValue(container)
    vi.stubGlobal('ResizeObserver', class {
      constructor(callback: () => void) { resize = callback }
      observe() { /* No layout in jsdom. */ }
      disconnect() { /* No layout in jsdom. */ }
    })
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
    vi.clearAllMocks()
  })

  it('uses the supplied coordinates and proportional circle areas with popup details', () => {
    render(<MapView data={[page([frankfurt, graz, missing])]} active pending={false} />)

    const markers = screen.getAllByTestId('marker')
    expect(markers.map((marker) => marker.getAttribute('data-center'))).toEqual(['50.11,8.68', '47.07,15.44'])
    const radii = markers.map((marker) => Number(marker.getAttribute('data-radius')))
    expect((radii[0] / radii[1]) ** 2).toBe(frankfurt.regesta / graz.regesta)
    expect(within(markers[0]).getByText('Frankfurt am Main')).toBeTruthy()
    expect(within(markers[0]).getByText('Regesten mit erschlossenem Ausstellungsort').nextElementSibling?.textContent).toBe('2')
    expect(within(markers[0]).getByText('1442-05-30')).toBeTruthy()
    expect(within(markers[0]).getByText('1442-10-12')).toBeTruthy()
    expect(within(markers[1]).getAllByText('Nicht verfügbar')).toHaveLength(2)
    const legend = within(screen.getByRole('group', { name: 'Markergrößen' }))
    expect(legend.getByText('16 Regesten')).toBeTruthy()
    expect(legend.getByText('4 Regesten')).toBeTruthy()
    expect(map.fitBounds).toHaveBeenCalledWith([[50.11, 8.68], [47.07, 15.44]], expect.any(Object))
  })

  it('shows unlocated records and missing coordinates separately without drawing markers', () => {
    render(<MapView data={[page([missing])]} active pending={false} />)

    expect(screen.queryByTestId('marker')).toBeNull()
    expect(map.fitBounds).not.toHaveBeenCalled()
    expect(screen.getByText('Regesten ohne Ausstellungsort (gesamte Abfrage)').nextElementSibling?.textContent).toBe('5')
    expect(screen.getByText('Ausstellungsorte ohne verfügbare Koordinaten (diese Seite)').nextElementSibling?.textContent).toBe('1')
    expect(screen.getByText('Ort ohne Koordinaten · 3 Regesten')).toBeTruthy()
    expect(screen.getByText('Auf dieser Ergebnisseite sind keine Ausstellungsorte mit Koordinaten verfügbar.')).toBeTruthy()
  })

  it('shows a German empty state and keeps totals from pages without named places', () => {
    const { rerender } = render(<MapView data={[]} active pending={false} />)
    expect(screen.getByText('Für diese Antwort sind keine Kartendaten verfügbar.')).toBeTruthy()
    rerender(<MapView data={[page([], { without_place: 12 })]} active pending={false} />)
    expect(screen.getByText('Regesten ohne Ausstellungsort (gesamte Abfrage)').nextElementSibling?.textContent).toBe('12')
    expect(screen.queryByTestId('map')).toBeNull()
  })

  it('switches between separate result pages and fits a single location', () => {
    const first = page([frankfurt], { total: 3, limit: 1, truncated: true })
    const second = page([graz], { total: 3, offset: 2, limit: 1, query: {
      ...first.query, date_from: '1445-01-01', date_to: '1445-12-31', offset: 2, limit: 1,
    } })
    render(<MapView data={[first, second]} active pending={false} />)

    expect(screen.getByText('Teilseite · Ausstellungsorte 1 von 3')).toBeTruthy()
    expect(map.setView).toHaveBeenCalledWith([50.11, 8.68], 9, { animate: false })
    fireEvent.change(screen.getByRole('combobox', { name: 'Kartenergebnis' }), { target: { value: '1' } })
    expect(screen.getByText('Teilseite · Ausstellungsorte 3 von 3')).toBeTruthy()
    expect(screen.getByText('Heft 4 · 1445-01-01 bis 1445-12-31')).toBeTruthy()
    expect(screen.queryByText('Frankfurt am Main')).toBeNull()
    expect(screen.getAllByTestId('marker')).toHaveLength(1)
    expect(map.setView).toHaveBeenLastCalledWith([47.07, 15.44], 9, { animate: false })
  })

  it('refreshes map size on resize and tab switch without refitting the same locations', () => {
    const data = [page([frankfurt, graz])]
    const { rerender } = render(<MapView data={data} active pending={false} />)

    expect(map.fitBounds).toHaveBeenCalledTimes(1)
    resize()
    rerender(<MapView data={data} active={false} pending={false} />)
    rerender(<MapView data={data} active pending={false} question="Frage" />)
    expect(map.invalidateSize).toHaveBeenCalledTimes(3)
    expect(map.fitBounds).toHaveBeenCalledTimes(1)
  })
})
