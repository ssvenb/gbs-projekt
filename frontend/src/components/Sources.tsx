import type { Source } from '../types/source'

type SourcesProps = {
  sources: Source[]
}

export function Sources({ sources }: SourcesProps) {
  if (sources.length === 0) return null

  return (
    <div className="message-sources">
      <span className="sources-label">Quellen</span>

      <div className="sources-list">
        {sources.map((source, index) => (
          <a
            key={`${source.url}-${index}`}
            className="source-link"
            href={source.url}
            target="_blank"
            rel="noopener noreferrer"
          >
            <span>{source.title}</span>
            <span className="source-arrow" aria-hidden="true">
              ↗
            </span>
          </a>
        ))}
      </div>
    </div>
  )
}