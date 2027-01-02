import { useState } from 'react'
import type { AgentActivity as Activity } from '../types/agent'
import type { AgentStep } from '../types/chat'

import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faChevronDown } from '@fortawesome/free-solid-svg-icons'

type AgentActivityProps = {
  reasoning?: string
  activities?: Activity[]
  steps?: AgentStep[]
  isStreaming?: boolean
}

function normalized(value: unknown): string | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  try {
    return JSON.stringify(value, (_key, item) => item && typeof item === 'object' && !Array.isArray(item)
      ? Object.fromEntries(Object.entries(item).sort(([a], [b]) => a.localeCompare(b))) : item)
  } catch { return null }
}

function details(value: unknown): string | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  try { return JSON.stringify(value, null, 2) } catch { return null }
}

function ToolRow({ activity, previous }: { activity: Activity; previous: Activity[] }) {
  const fingerprint = normalized(activity.arguments)
  const repeated = fingerprint !== null && previous.some((prior) =>
    prior.toolName === activity.toolName && normalized(prior.arguments) === fingerprint)
  return (
    <li className="agent-tool-item">
      <details className="agent-tool-details">
        <summary>
          <span className="agent-tool-name">{activity.toolName}</span>
          {repeated && <span className="agent-tool-repeat">Wiederholt</span>}
          <span className={`agent-tool-status ${activity.status}`}>
            {activity.status === 'running' ? 'Läuft...' : activity.status === 'success' ? 'Erfolgreich' : 'Fehler'}
          </span>
        </summary>
        <div className="agent-tool-content">
          <div><strong>Argumente</strong><pre>{details(activity.arguments) ?? 'Nicht verfügbar'}</pre></div>
          <div><strong>Ergebnis</strong><pre>{details(activity.summary) ?? 'Nicht verfügbar'}</pre></div>
        </div>
      </details>
    </li>
  )
}

export function AgentActivity({ reasoning = '', activities = [], steps, isStreaming = false }: AgentActivityProps) {
  const [manualExpanded, setManualExpanded] = useState<boolean | null>(null)
  const displaySteps = steps?.length ? steps : (reasoning || activities.length
    ? [{ round: 1, reasoning, activities }] : [])
  if (!displaySteps.length && !isStreaming) return null
  const expanded = manualExpanded ?? isStreaming

  return (
    <details className="agent-activity" open={expanded}>
      <summary className="agent-activity-header" onClick={(event) => {
        event.preventDefault()
        setManualExpanded(!expanded)
      }}>
        <span className="agent-activity-title"><span aria-hidden="true">◈</span> Agent-Aktivität · {displaySteps.length} {displaySteps.length === 1 ? 'Schritt' : 'Schritte'}</span>
        <span className="agent-activity-header-right">
          <FontAwesomeIcon icon={faChevronDown} className="agent-activity-chevron" />
        </span>
      </summary>
      <div className="agent-activity-body">
        {displaySteps.map((step, index) => {
          const before = displaySteps.slice(0, index).flatMap((earlier) => earlier.activities)
          return (
            <details key={index} className="agent-step" open={isStreaming && index === displaySteps.length - 1}>
              <summary>Schritt {step.round}{isStreaming && index === displaySteps.length - 1 ? ' · Läuft...' : ''}</summary>
              {step.reasoning && <div className="agent-reasoning-content">{step.reasoning}</div>}
              {step.activities.length > 0 && <ul className="agent-tool-list">
                {step.activities.map((activity, toolIndex) =>
                  <ToolRow key={activity.id} activity={activity} previous={[...before, ...step.activities.slice(0, toolIndex)]} />)}
              </ul>}
              {!step.reasoning && !step.activities.length && isStreaming && <p>Warte auf Modellausgabe...</p>}
            </details>
          )
        })}
        {!displaySteps.length && isStreaming && <p>Warte auf Modellausgabe...</p>}
      </div>
    </details>
  )
}
