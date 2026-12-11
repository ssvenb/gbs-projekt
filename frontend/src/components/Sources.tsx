import { useId, useState } from 'react'
import type { Source } from '../types/source'

type SourcesProps = {
  sources: Source[]
  onSelect: (identifier: string) => void
}

const PREVIEW_COUNT = 6

export function Sources({ sources, onSelect }: SourcesProps) {
  const [expanded, setExpanded] = useState(false)
  const listId = useId()
  if (sources.length === 0) return null

  const cited = sources.filter((source) => source.cited)
  const retrieved = sources.filter((source) => !source.cited)
  const visibleCited = expanded ? cited : cited.slice(0, PREVIEW_COUNT)
  const visibleRetrieved = expanded ? retrieved : retrieved.slice(0, PREVIEW_COUNT - visibleCited.length)
  const hiddenCount = sources.length - PREVIEW_COUNT
  const moreLabel = hiddenCount === 1 ? '1 weitere Quelle anzeigen' : `${hiddenCount} weitere Quellen anzeigen`
  const groups = [
    { label: 'Zitiert', sources: visibleCited },
    { label: cited.length ? 'Zusätzlich abgerufen' : 'Abgerufen', sources: visibleRetrieved },
  ]

  return (
    <div className="message-sources" role="group" aria-label="Quellen">
      <span className="sources-label">Quellen</span>

      <div className="source-list-body">
        <div className="source-groups" id={listId} data-expanded={expanded}>
          {groups.filter((group) => group.sources.length > 0).map((group) => (
            <div className="sources-list" key={group.label}>
              <span className="sources-label">{group.label}</span>
              {group.sources.map((source) => (
                <span className="source-entry" key={source.identifier}>
                  <button
                    type="button"
                    className="source-link"
                    onClick={() => onSelect(source.identifier)}
                  >
                    {source.identifier}
                  </button>
                  {source.url && (
                    <a
                      className="source-link source-arrow"
                      href={source.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={`${source.identifier} bei Regesta Imperii öffnen`}
                    >
                      ↗
                    </a>
                  )}
                </span>
              ))}
            </div>
          ))}
        </div>
        {hiddenCount > 0 && (
          <button
            type="button"
            className="source-link sources-toggle"
            aria-expanded={expanded}
            aria-controls={listId}
            onClick={() => setExpanded(!expanded)}
          >
            {expanded ? 'Weniger Quellen anzeigen' : moreLabel}
          </button>
        )}
      </div>
    </div>
  )
}
