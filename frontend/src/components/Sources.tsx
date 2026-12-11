import type { Source } from '../types/source'

type SourcesProps = {
  sources: Source[]
  onSelect: (identifier: string) => void
}

export function Sources({ sources, onSelect }: SourcesProps) {
  if (sources.length === 0) return null

  const cited = sources.filter((source) => source.cited)
  const retrieved = sources.filter((source) => !source.cited)
  const groups = [
    { label: 'Zitiert', sources: cited },
    { label: cited.length ? 'Zusätzlich abgerufen' : 'Abgerufen', sources: retrieved },
  ]

  return (
    <div className="message-sources" role="group" aria-label="Quellen">
      <span className="sources-label">Quellen</span>

      <div className="source-groups">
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
    </div>
  )
}
