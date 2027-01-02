import { useEffect, useId, useRef, useState } from 'react'
import { fetchRegestText } from '../../services/sourceApi'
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

export function SourceView({ sources, selection, active }: SourceViewProps) {
  const viewId = useId()
  const selectedHeading = useRef<HTMLHeadingElement>(null)
  const selectedDetails = useRef<HTMLDetailsElement>(null)
  const focusedSelection = useRef<SourceSelection | null>(null)
  const [details, setDetails] = useState<Record<string, string | null>>({})
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})
  const [collapsedSelection, setCollapsedSelection] = useState<SourceSelection | null>(null)
  const [manualLoading, setManualLoading] = useState<string | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const selectedSource = sources.find((source) => source.identifier === selection?.identifier)
  const selectedIdentifier = selectedSource?.identifier
  const needsFullText = !!selectedSource && (!selectedSource.text || selectedSource.text_truncated !== false)
  const selectedHasDetail = !!selectedIdentifier && Object.hasOwn(details, selectedIdentifier)

  useEffect(() => {
    if (!active || !selectedIdentifier || !needsFullText || selectedHasDetail) return
    const controller = new AbortController()
    fetchRegestText(selectedIdentifier, controller.signal).then((text) => {
      setDetails((previous) => ({ ...previous, [selectedIdentifier]: text }))
      setFailed(null)
    }).catch(() => {
      if (!controller.signal.aborted) {
        setFailed(selectedIdentifier)
      }
    })
    return () => controller.abort()
  }, [active, selectedIdentifier, needsFullText, selectedHasDetail])

  async function loadText(identifier: string) {
    setManualLoading(identifier)
    setFailed(null)
    try {
      const text = await fetchRegestText(identifier)
      setDetails((previous) => ({ ...previous, [identifier]: text }))
    } catch {
      setFailed(identifier)
    } finally {
      setManualLoading(null)
    }
  }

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
        const fetched = Object.hasOwn(details, source.identifier)
        const isExpanded = selected && collapsedSelection !== selection ? true : expanded[source.identifier] ?? false
        const loading = manualLoading === source.identifier ||
          (selected && needsFullText && !fetched && failed !== source.identifier)
        const originalText = source.text?.trim() || source.summary?.trim()
        const fullText = details[source.identifier]?.trim()
        const text = isExpanded && fullText ? fullText : originalText
        const canExpand = !source.text || source.text_truncated !== false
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
              <section id={`${headingId}-text`}>
                {text ? (
                  <>
                    <h4>{(isExpanded && fullText) || source.text ? 'Regestentext' : 'Auszug'}</h4>
                    <p className="source-text">{text}</p>
                  </>
                ) : <p>Kein Regestentext verfügbar.</p>}
              </section>
              {isExpanded && loading && <p role="status">Volltext wird geladen.</p>}
              {isExpanded && failed === source.identifier && <p role="status">Volltext konnte nicht geladen werden.</p>}
              {isExpanded && fetched && !fullText && <p>Volltext in der lokalen Quelle nicht verfügbar.</p>}
              {canExpand && (
                <button className="source-link source-text-toggle" type="button" aria-expanded={isExpanded}
                  aria-controls={`${headingId}-text`} onClick={() => {
                    setExpanded((previous) => ({ ...previous, [source.identifier]: !isExpanded }))
                    if (selected && isExpanded) setCollapsedSelection(selection)
                    if (!isExpanded && !fetched) void loadText(source.identifier)
                }}>
                  {isExpanded ? 'Weniger anzeigen' : 'Mehr anzeigen'}
                </button>
              )}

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
