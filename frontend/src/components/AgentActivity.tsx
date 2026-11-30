
import type { AgentActivity as Activity } from '../types/agent'

import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faChevronDown } from '@fortawesome/free-solid-svg-icons'

type AgentActivityProps = {
  reasoning?: string
  activities?: Activity[]
  isStreaming?: boolean
}

export function AgentActivity({
  reasoning = '',
  activities = [],
  isStreaming = false,
}: AgentActivityProps) {
  const hasContent = Boolean(reasoning || activities.length)

  if (!hasContent && !isStreaming) {
    return null
  }

  return (
    <details className="agent-activity" open>
      <summary className="agent-activity-header">
        <span className="agent-activity-title">
            <span aria-hidden="true">◈</span>
            Reasoning & Agent-Aktivitäten
        </span>

        <span className="agent-activity-header-right">
            {isStreaming && (
            <span className="agent-activity-live">
                Wird verarbeitet...
            </span>
            )}

            <FontAwesomeIcon
            icon={faChevronDown}
            className="agent-activity-chevron"
            />
        </span>
      </summary>

      <div className="agent-activity-body">
        {(reasoning || (isStreaming && !activities.length)) && (
          <section className="agent-reasoning">
            <h4>Reasoning</h4>

            <div className="agent-reasoning-content">
              {reasoning || 'Warte auf Modellausgabe...'}
              {isStreaming && (
                <span className="streaming-cursor">▍</span>
              )}
            </div>
          </section>
        )}

        {activities.length > 0 && (
          <section className="agent-tools">
            <h4>Tool-Aktivitäten</h4>

            <ul className="agent-tool-list">
              {activities.map((activity) => (
                <li
                  key={activity.id}
                  className="agent-tool-item"
                >
                  <span className="agent-tool-name">
                    {activity.toolName}
                  </span>

                  <span
                    className={`agent-tool-status ${activity.status}`}
                  >
                    {activity.status === 'running'
                      ? 'Läuft...'
                      : activity.status === 'success'
                        ? 'Erfolgreich'
                        : 'Fehler'}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </details>
  )
}
