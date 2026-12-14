import { useId } from 'react'
import type { TimelineLookupRequest, TimelineLookupResponse, TimelineRegest } from '../../types/visualization'

export type TimelineLookupState = { request: TimelineLookupRequest } & (
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'success'; page: TimelineLookupResponse }
)

const formatCount = new Intl.NumberFormat('de-DE').format

function RegestPreview({ item }: { item: TimelineRegest }) {
  const range = [...new Set([item.start_date, item.end_date].filter(Boolean))].join(' – ')
  const date = item.date || range || 'Nicht verfügbar'

  return (
    <article className="source-record" aria-label={item.identifier}>
      <h4>{item.identifier}</h4>
      <dl>
        <dt>Datum</dt>
        <dd>
          {date}{item.date && range && range !== date && item.start_date && item.end_date && item.start_date !== item.end_date
            ? ` (${range})` : ''}{item.date_uncertain ? ' (unsicher)' : ''}
        </dd>
        <dt>Ausstellungsort</dt>
        <dd>{item.place || 'Nicht verfügbar'}{item.place && item.place_inferred ? ' (erschlossen)' : ''}</dd>
      </dl>
      <p className="source-text">{item.summary || 'Kein Regestenauszug verfügbar.'}</p>
      {item.summary_truncated && <p className="sources-label">Der Text ist gekürzt.</p>}
      {item.url && (
        <a className="source-link" href={item.url} target="_blank" rel="noopener noreferrer">
          Bei Regesta Imperii öffnen
        </a>
      )}
    </article>
  )
}

export function TimelineLookupResults({ lookup, onPageChange }: {
  lookup: TimelineLookupState
  onPageChange: (offset: number) => void
}) {
  const headingId = useId()
  const { bucket } = lookup.request
  const page = lookup.status === 'success' ? lookup.page : null
  const listLabel = page?.items.length
    ? `Regesten ${formatCount(page.offset + 1)}–${formatCount(page.offset + page.items.length)} von ${formatCount(page.total)}`
    : 'Keine Regesten für diesen Zeitraum gefunden.'

  return (
    <section className="timeline-lookup" aria-labelledby={headingId}>
      <h3 id={headingId}>Regesten · {bucket.group}</h3>
      <p>Erwartete Regesten laut Zeitleiste: {formatCount(bucket.regesta)}</p>
      {lookup.status === 'loading' && <p role="status">Die Regesten werden geladen …</p>}
      {lookup.status === 'error' && <p className="timeline-lookup-error" role="alert">{lookup.message}</p>}

      {page && <p role="status">{listLabel}</p>}
      {page && page.items.length > 0 && (
        <ol className="timeline-regest-list" aria-label="Regestenliste" tabIndex={0}>
          {page.items.map((item) => (
            <li key={JSON.stringify([item.identifier, item.exchange_identifier])}>
              <RegestPreview item={item} />
            </li>
          ))}
        </ol>
      )}
      <nav className="timeline-lookup-pages" aria-label="Regestenseiten">
        <button
          type="button"
          className="source-link"
          disabled={!page || page.offset === 0}
          onClick={() => page && onPageChange(Math.max(0, page.offset - page.limit))}
        >
          Vorherige Regestenseite
        </button>
        <button
          type="button"
          className="source-link"
          disabled={!page?.truncated}
          onClick={() => page && onPageChange(page.offset + page.limit)}
        >
          Nächste Regestenseite
        </button>
      </nav>
    </section>
  )
}
