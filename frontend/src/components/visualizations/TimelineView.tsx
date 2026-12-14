import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { BarShapeProps, YAxisTickContentProps } from 'recharts'
import type { TimelineBucket, TimelineResult } from '../../types/visualization'
import './TimelineView.css'

export type TimelineGroupSelection = {
  query: TimelineResult['query']
  bucket: TimelineBucket
}

export type TimelineViewProps = {
  data: readonly TimelineResult[]
  question?: string
  pending?: boolean
  active?: boolean
  onGroupSelect?: (selection: TimelineGroupSelection) => void
}

const formatCount = new Intl.NumberFormat('de-DE').format

function aggregationLabel({ group_by }: TimelineResult['query']) {
  return group_by === 'year' ? 'Jahr' : 'Jahrzehnt'
}

function volumeLabel({ heft }: TimelineResult['query']) {
  return heft ? `Heft ${heft}` : 'Alle Hefte'
}

function dateLabel({ date_from, date_to }: TimelineResult['query']) {
  if (date_from && date_to) return `${date_from} bis ${date_to}`
  if (date_from) return `Ab ${date_from}`
  if (date_to) return `Bis ${date_to}`
}

function pageLabel({ items, offset, total, truncated }: TimelineResult) {
  const first = offset + 1
  const last = offset + items.length
  const range = items.length > 1 ? `${formatCount(first)}–${formatCount(last)}` : formatCount(items.length ? first : 0)
  const label = `Zeitgruppen ${range} von ${formatCount(total)}`
  return truncated || offset > 0 || items.length < total ? `Teilseite · ${label}` : label
}

function uncertaintyLabel(bucket: TimelineBucket) {
  if (bucket.uncertain === null) return 'Zeitliche Zuordnung nicht verfügbar'
  return bucket.uncertain ? 'Unsicher: Datierung über mehrere Zeitgruppen' : 'Einer Zeitgruppe zugeordnet'
}

function GroupTick({ x, y, payload }: YAxisTickContentProps) {
  const group = String(payload.value)
  const prefix = 'unsicher '

  return (
    <text x={x} y={y} textAnchor="end" className="timeline-group-label">
      {group.startsWith(prefix) ? (
        <>
          <tspan x={x} dy="-.3em">{prefix}</tspan>
          <tspan x={x} dy="1.15em">{group.slice(prefix.length)}</tspan>
        </>
      ) : <tspan dy=".35em">{group}</tspan>}
    </text>
  )
}

function TimelineChart({ result, onGroupSelect }: {
  result: TimelineResult
  onGroupSelect?: TimelineViewProps['onGroupSelect']
}) {
  const { query, items } = result

  function renderBar({ x, y, width, height, originalDataIndex }: BarShapeProps) {
    const bucket = items[originalDataIndex]
    const select = onGroupSelect && (() => onGroupSelect({ query, bucket }))
    const label = `${bucket.group}, ${formatCount(bucket.regesta)} ${bucket.regesta === 1 ? 'Regest' : 'Regesten'}`

    return (
      <rect
        x={x}
        y={y}
        width={width}
        height={height}
        rx={3}
        className={bucket.uncertain ? 'timeline-bar timeline-bar-uncertain' : 'timeline-bar'}
        aria-label={label}
        role={select ? 'button' : 'img'}
        tabIndex={select ? 0 : undefined}
        onClick={select}
        onKeyDown={select && ((event) => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault()
            event.stopPropagation()
            select()
          }
        })}
      />
    )
  }

  return (
    <div className="timeline-chart">
      <ResponsiveContainer width="100%" height={Math.max(108, items.length * 38 + 32)}>
        <BarChart data={items} layout="vertical" aria-label={`Regesten je ${aggregationLabel(query)}`}>
          <CartesianGrid horizontal={false} stroke="#e2e8f0" />
          <XAxis type="number" allowDecimals={false} tickFormatter={formatCount} tick={{ fontSize: 12, fill: '#475569' }} />
          <YAxis type="category" dataKey="group" width={114} interval={0} tick={GroupTick} />
          <Tooltip
            cursor={{ fill: '#f1f5f9' }}
            content={({ active, label }) => {
              const bucket = active && items.find(({ group }) => group === label)
              if (!bucket) return null

              return (
                <div className="timeline-tooltip" role="status">
                  <strong>{bucket.group}</strong>
                  <span>{formatCount(bucket.regesta)} {bucket.regesta === 1 ? 'Regest' : 'Regesten'}</span>
                  <span>{uncertaintyLabel(bucket)}</span>
                </div>
              )
            }}
          />
          <Bar dataKey="regesta" name="Regesten" maxBarSize={24} shape={renderBar} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function TimelineView({ data, question, pending = false, active = true, onGroupSelect }: TimelineViewProps) {
  const [selectedIndex, setSelectedIndex] = useState(0)
  const index = data[selectedIndex] ? selectedIndex : 0
  const result = data[index]
  const questionLabel = question && <p className="timeline-question"><strong>Frage</strong> {question}</p>

  if (!result) {
    return (
      <div className="timeline-view">
        {questionLabel}
        <p className="timeline-empty">{pending ? 'Die Antwort wird erstellt …' : 'Für diese Antwort sind keine Zeitdaten verfügbar.'}</p>
      </div>
    )
  }

  const { query, items, total_regesta } = result
  const dateRange = dateLabel(query)
  const groupedCount = items.reduce((count, bucket) => count + bucket.regesta, 0)

  return (
    <div className="timeline-view">
      {questionLabel}
      {data.length > 1 && (
        <label className="timeline-result-picker">
          Zeitleistenergebnis
          <select value={index} onChange={(event) => setSelectedIndex(Number(event.target.value))}>
            {data.map((page, i) => (
              <option value={i} key={i}>
                {[i + 1, aggregationLabel(page.query), volumeLabel(page.query), dateLabel(page.query), page.query.place, pageLabel(page)]
                  .filter(Boolean).join(' · ')}
              </option>
            ))}
          </select>
        </label>
      )}

      <div className="timeline-query">
        <strong>{aggregationLabel(query)} · {volumeLabel(query)}</strong>
        {dateRange && <span>Abfragezeitraum: {dateRange}</span>}
        {query.place && <span>Ausstellungsort: {query.place}</span>}
        {query.entity_uuid && (
          <span>Registereintrag: {query.entity_uuid} ({query.include_subentries ? 'mit Unterlemmata' : 'ohne Unterlemmata'})</span>
        )}
        <span>{pageLabel(result)}</span>
      </div>

      {/* Mount the chart only when it can measure the panel. Keep the selected result across tab switches. */}
      {items.length > 0 ? active && <TimelineChart key={index} result={result} onGroupSelect={onGroupSelect} /> : (
        <p className="timeline-empty">Auf dieser Ergebnisseite sind keine Zeitgruppen verfügbar.</p>
      )}

      <dl className="timeline-counts">
        <dt>Regesten gesamt (Abfrage)</dt>
        <dd>{formatCount(total_regesta)}</dd>
        <dt>Regesten in angezeigten Zeitgruppen</dt>
        <dd>{formatCount(groupedCount)}</dd>
      </dl>
      <p className="timeline-note">Die Gesamtzahl kann Regesten ohne vollständige Datumsgrenzen enthalten, die keiner Zeitgruppe zugeordnet sind.</p>
    </div>
  )
}
