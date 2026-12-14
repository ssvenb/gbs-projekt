import { useEffect, useMemo, useRef, useState } from 'react'
import type { LatLngTuple } from 'leaflet'
import { CircleMarker, MapContainer, Popup, TileLayer, ZoomControl, useMap } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import type { ItineraryPlace, ItineraryResult } from '../../types/visualization'

type MapViewProps = {
  data: ItineraryResult[]
  question?: string
  pending: boolean
  active: boolean
}

const MAX_RADIUS = 32
const DETAIL_ZOOM = 9
const MARKER_STYLE = { color: '#24599b', fillOpacity: 0.45, weight: 1 }

function hasCoordinates(place: ItineraryPlace): place is ItineraryPlace & { latitude: number; longitude: number } {
  const { latitude, longitude } = place
  return typeof latitude === 'number' && typeof longitude === 'number' &&
    Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180
}

function queryLabel({ query }: ItineraryResult) {
  const volume = query.heft ? `Heft ${query.heft}` : 'Alle Hefte'
  if (query.date_from && query.date_to) return `${volume} · ${query.date_from} bis ${query.date_to}`
  if (query.date_from) return `${volume} · ab ${query.date_from}`
  if (query.date_to) return `${volume} · bis ${query.date_to}`
  return volume
}

function pageLabel(result: ItineraryResult) {
  const first = result.offset + 1
  const last = result.offset + result.items.length
  const range = result.items.length > 1 ? `${first}–${last}` : String(result.items.length ? first : 0)
  const label = `Ausstellungsorte ${range} von ${result.total}`
  return result.truncated || result.offset > 0 || result.items.length < result.total ? `Teilseite · ${label}` : label
}

function MapViewport({ positions, active }: { positions: LatLngTuple[]; active: boolean }) {
  const map = useMap()
  const lastFit = useRef<LatLngTuple[] | null>(null)

  useEffect(() => {
    if (!active) return
    const container = map.getContainer()
    container.setAttribute('aria-label', 'Karte der Ausstellungsorte')

    function refresh() {
      if (!container.clientWidth || !container.clientHeight) return
      map.invalidateSize({ animate: false, debounceMoveend: true })
      if (!positions.length || lastFit.current === positions) return

      if (positions.length === 1) {
        map.setView(positions[0], DETAIL_ZOOM, { animate: false })
      } else {
        const padding = MAX_RADIUS + 8
        map.fitBounds(positions, { maxZoom: DETAIL_ZOOM, padding: [padding, padding], animate: false })
      }
      lastFit.current = positions
    }

    refresh()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(refresh)
    observer.observe(container)
    return () => observer.disconnect()
  }, [active, map, positions])

  return null
}

export function MapView({ data, question, pending, active }: MapViewProps) {
  const [selectedIndex, setSelectedIndex] = useState(0)
  const index = data[selectedIndex] ? selectedIndex : 0
  const result = data[index]
  const { places, positions, missing } = useMemo(() => {
    const items = result?.items ?? []
    const places = items.filter(hasCoordinates)
    return {
      places,
      positions: places.map(({ latitude, longitude }): LatLngTuple => [latitude, longitude]),
      missing: items.filter((place) => !hasCoordinates(place)),
    }
  }, [result])

  const counts = [...new Set(places.map((place) => place.regesta))].sort((a, b) => a - b)
  const scale = Math.min(3, MAX_RADIUS / Math.sqrt(counts.at(-1) ?? 0))
  const radius = (count: number) => scale * Math.sqrt(count)
  const legendCounts = [...new Set([counts[0], counts[Math.floor(counts.length / 2)], counts.at(-1)])]
    .filter((count) => count !== undefined)

  return (
    <div className="map-view">
      {question && <p className="map-question"><strong>Frage</strong> {question}</p>}
      {result ? (
        <>
          {data.length > 1 && (
            <label className="map-result-picker">
              Kartenergebnis
              <select value={index} onChange={(event) => setSelectedIndex(Number(event.target.value))}>
                {data.map((page, i) => (
                  <option value={i} key={i}>{i + 1} · {queryLabel(page)} · {pageLabel(page)}</option>
                ))}
              </select>
            </label>
          )}
          <div className="map-query">
            <strong>{queryLabel(result)}</strong>
            <span>{pageLabel(result)}</span>
          </div>

          {places.length ? (
            <>
              <MapContainer center={positions[0]} zoom={DETAIL_ZOOM} zoomControl={false} className="regesta-map">
                <ZoomControl zoomInTitle="Vergrößern" zoomOutTitle="Verkleinern" />
                <TileLayer
                  url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-Mitwirkende'
                />
                <MapViewport positions={positions} active={active} />
                {places.map((place, i) => (
                  <CircleMarker key={place.place} center={positions[i]} radius={radius(place.regesta)} pathOptions={MARKER_STYLE}>
                    <Popup>
                      <strong>{place.place}</strong>
                      <dl className="map-popup">
                        <dt>Regesten</dt><dd>{place.regesta}</dd>
                        <dt>Regesten mit erschlossenem Ausstellungsort</dt><dd>{place.inferred}</dd>
                        <dt>Frühestes Datum</dt><dd>{place.first_date ?? 'Nicht verfügbar'}</dd>
                        <dt>Spätestes Datum</dt><dd>{place.last_date ?? 'Nicht verfügbar'}</dd>
                      </dl>
                    </Popup>
                  </CircleMarker>
                ))}
              </MapContainer>
              <div className="map-legend" aria-label="Markergrößen" role="group">
                {legendCounts.map((count) => (
                  <span key={count}>
                    <i aria-hidden="true" style={{ width: 2 * radius(count), height: 2 * radius(count) }} />
                    {count} {count === 1 ? 'Regest' : 'Regesten'}
                  </span>
                ))}
              </div>
            </>
          ) : <p className="map-empty">Auf dieser Ergebnisseite sind keine Ausstellungsorte mit Koordinaten verfügbar.</p>}

          <dl className="map-gaps">
            <dt>Regesten ohne Ausstellungsort (gesamte Abfrage)</dt>
            <dd>{result.without_place}</dd>
            <dt>Ausstellungsorte ohne verfügbare Koordinaten (diese Seite)</dt>
            <dd>{missing.length}</dd>
          </dl>
          {missing.length > 0 && (
            <details className="map-missing">
              <summary>Orte ohne Koordinaten und ihre Regestenzahlen</summary>
              <ul>{missing.map((place) => <li key={place.place}>{place.place} · {place.regesta} {place.regesta === 1 ? 'Regest' : 'Regesten'}</li>)}</ul>
            </details>
          )}
        </>
      ) : <p className="map-empty">{pending ? 'Die Antwort wird erstellt …' : 'Für diese Antwort sind keine Kartendaten verfügbar.'}</p>}
    </div>
  )
}
