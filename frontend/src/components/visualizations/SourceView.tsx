import { useEffect, useId, useRef, useState } from 'react'
import type { Source, SourceSelection } from '../../types/source'

type SourceViewProps = {
  sources: Source[]
  selection: SourceSelection | null
  active: boolean
}

const roleSources: Record<string, string> = {
  register: 'Register',
  llm: 'LLM-Annotation',
  manual: 'Manuell',
}

const PREVIEW_CHARACTERS = 260
const PREVIEW_LINES = 3

type TextPreviewProps = {
  text: string
  title: string
  truncated: boolean | null
}

function TextPreview({ text, title, truncated }: TextPreviewProps) {
  const [expanded, setExpanded] = useState(false)
  const textId = useId()
  const firstLines = text.split('\n', PREVIEW_LINES).join('\n')
  const excerpt = firstLines.slice(0, PREVIEW_CHARACTERS)
  const hasMore = excerpt.length < text.length
  const preview = firstLines.length > excerpt.length ? excerpt.replace(/\s+\S*$/, '') : excerpt

  return (
    <section>
      <h4>{title}</h4>
      <p className="source-text" id={textId}>{expanded || !hasMore ? text : `${preview.trimEnd()}…`}</p>
      {truncated && <p className="sources-label">Der Text ist gekürzt.</p>}
      {hasMore && (
        <button
          className="source-link source-text-toggle"
          type="button"
          aria-expanded={expanded}
          aria-controls={textId}
          onClick={() => setExpanded(!expanded)}
        >
          {expanded ? 'Weniger anzeigen' : 'Mehr anzeigen'}
        </button>
      )}
    </section>
  )
}

export function SourceView({ sources, selection, active }: SourceViewProps) {
  const viewId = useId()
  const selectedHeading = useRef<HTMLHeadingElement>(null)
  const selectedDetails = useRef<HTMLDetailsElement>(null)
  const focusedSelection = useRef<SourceSelection | null>(null)

  useEffect(() => {
    if (active && selection && focusedSelection.current !== selection && selectedHeading.current) {
      if (selectedDetails.current) selectedDetails.current.open = true
      selectedHeading.current.focus({ preventScroll: true })
      selectedHeading.current.scrollIntoView({ block: 'nearest' })
      focusedSelection.current = selection
    }
  }, [active, selection])

  return (
    <div className="source-view">
      {sources.map((source, index) => {
        const selected = selection?.identifier === source.identifier
        const headingId = `${viewId}-source-${index}`
        const dates = [...new Set([source.start_date, source.end_date].filter(Boolean))].join(' – ')
        const date = source.date || dates || 'Nicht verfügbar'
        const regestText = source.text?.trim()
        const text = regestText || source.summary?.trim()
        const truncated = regestText ? source.text_truncated : source.summary_truncated
        const notes = [
          { label: 'Originaldatierung', field: source.original_date },
          { label: 'Überlieferung', field: source.archival_history },
          { label: 'Rückvermerk', field: source.verso_note },
          { label: 'Fußnoten', field: source.footnotes },
        ].filter(({ field }) => field?.text)
        const roles = [...source.entities, ...source.roles]

        return (
          <article className="source-record" data-selected={selected} key={source.identifier} aria-labelledby={headingId}>
            <header>
              <h3 id={headingId} ref={selected ? selectedHeading : undefined} tabIndex={-1}>{source.identifier}</h3>
              <span className="sources-label">{source.cited ? 'Zitiert' : 'Abgerufen'}</span>
            </header>
            <dl>
              <dt>Datum</dt>
              <dd>
                {date}{source.start_date && source.end_date && source.start_date !== source.end_date && dates !== date
                  ? ` (${dates})` : ''}{source.date_uncertain ? ' (unsicher)' : ''}
              </dd>
              <dt>Ausstellungsort</dt>
              <dd>{source.place || source.place_original || 'Nicht verfügbar'}{source.place_inferred ? ' (erschlossen)' : ''}</dd>
              {source.place_original && source.place_original !== source.place && source.place && (
                <>
                  <dt>Ortsangabe im Original</dt>
                  <dd>{source.place_original}</dd>
                </>
              )}
            </dl>
            {source.url && (
              <a className="source-link" href={source.url} target="_blank" rel="noopener noreferrer">
                Bei Regesta Imperii öffnen <span className="source-arrow" aria-hidden="true">↗</span>
              </a>
            )}

            <details className="source-details" open ref={selected ? selectedDetails : undefined}>
              <summary>Regestdetails</summary>
              {text ? (
                <TextPreview text={text} title={regestText ? 'Regestentext' : 'Auszug'} truncated={truncated} />
              ) : <p>Kein Regestentext verfügbar.</p>}

              {(notes.length > 0 || roles.length > 0 || source.duplicates.length > 0) && (
                <details>
                  <summary>Weitere Angaben</summary>
                  {notes.map(({ label, field }) => (
                    <section key={label}>
                      <h4>{label}</h4>
                      <p className="source-text">{field?.text}</p>
                      {field?.truncated && <p className="sources-label">Der Text ist gekürzt.</p>}
                    </section>
                  ))}
                  {roles.length > 0 && (
                    <section>
                      <h4>Registereinträge</h4>
                      <ul>{roles.map((entry, index) => (
                        <li key={`${entry.uuid}-${entry.role}-${entry.source}-${index}`}>
                          {[entry.label, entry.role, roleSources[entry.source] ?? entry.source].filter(Boolean).join(' · ')}
                        </li>
                      ))}</ul>
                    </section>
                  )}
                  {source.duplicates.length > 0 && (
                    <section>
                      <h4>Dublettensignaturen</h4>
                      <p>{source.duplicates.join(', ')}</p>
                    </section>
                  )}
                </details>
              )}
            </details>
          </article>
        )
      })}
    </div>
  )
}
