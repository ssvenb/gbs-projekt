import { useId } from 'react'

type ChatSettingsProps = {
  showTokenUsage: boolean
  onShowTokenUsageChange: (visible: boolean) => void
  showAgentActivity: boolean
  onShowAgentActivityChange: (visible: boolean) => void
}

export function ChatSettings({ showTokenUsage, onShowTokenUsageChange, showAgentActivity, onShowAgentActivityChange }: ChatSettingsProps) {
  const descriptionId = useId()

  return (
    <details className="chat-settings">
      <summary>Einstellungen</summary>
      <div className="chat-settings-panel">
        <label>
          <input
            type="checkbox"
            checked={showTokenUsage}
            onChange={(event) => onShowTokenUsageChange(event.target.checked)}
            aria-describedby={descriptionId}
          />
          Token-Verbrauch anzeigen
        </label>
        <p id={descriptionId}>Zeigt den Token-Verbrauch und die Anzahl der LLM-Aufrufe unter jeder Antwort an.</p>
        <label>
          <input type="checkbox" checked={showAgentActivity}
            onChange={(event) => onShowAgentActivityChange(event.target.checked)} />
          Gedankengang und Tool-Aufrufe anzeigen
        </label>
      </div>
    </details>
  )
}
