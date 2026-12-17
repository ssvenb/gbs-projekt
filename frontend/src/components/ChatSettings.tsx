import { useId } from 'react'

type ChatSettingsProps = {
  showTokenUsage: boolean
  onShowTokenUsageChange: (visible: boolean) => void
}

export function ChatSettings({ showTokenUsage, onShowTokenUsageChange }: ChatSettingsProps) {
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
      </div>
    </details>
  )
}
