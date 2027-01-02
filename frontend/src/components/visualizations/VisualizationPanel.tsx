import { useId, useRef, type KeyboardEvent } from 'react'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import {
  faClock,
  faFileLines,
  faIdCard,
  faMapLocationDot,
  faShareNodes,
} from '@fortawesome/free-solid-svg-icons'
import type { VisualizationView } from '../../types/view'
import type { Source, SourceSelection } from '../../types/source'
import { SourceView } from './SourceView'
import { VisualizationPlaceholder } from './VisualizationPlaceholder'
import { MapView } from './MapView'
import { TimelineView } from './TimelineView'
import { ProfileView } from './ProfileView'
import { NetworkView } from './NetworkView'
import { lookupTimelineRegesta } from '../../services/timelineApi'
import type { ExternalProfile, ItineraryResult, NetworkNode, PersonNetworkResult, TimelineResult } from '../../types/visualization'

const views = [
  {
    id: 'map',
    label: 'Karte',
    icon: faMapLocationDot,
  },
  {
    id: 'timeline',
    label: 'Zeitleiste',
    icon: faClock,
  },
  {
    id: 'network',
    label: 'Personennetzwerk',
    icon: faShareNodes,
    emptyMessage: 'Keine Personenbeziehungen verfügbar.',
  },
  {
    id: 'profile',
    label: 'Steckbrief',
    icon: faIdCard,
    emptyMessage: 'Kein Steckbrief verfügbar.',
  },
  {
    id: 'sources',
    label: 'Quellenansicht',
    icon: faFileLines,
    emptyMessage: 'Für diese Antwort sind keine Quellen verfügbar.',
  },
] as const

type VisualizationPanelProps = {
  activeView: VisualizationView
  onViewChange: (view: VisualizationView) => void
  sources: Source[]
  sourceMessageId?: string
  sourceSelection: SourceSelection | null
  mapData: ItineraryResult[]
  mapMessageId?: string
  mapQuestion?: string
  mapPending: boolean
  timelineData: TimelineResult[]
  timelineMessageId?: string
  timelineQuestion?: string
  timelinePending: boolean
  profileData: ExternalProfile[]
  profileSources: Source[]
  selectedPerson: NetworkNode | null
  networkData: PersonNetworkResult[]
  networkMessageId?: string
  networkQuestion?: string
  networkPending: boolean
  onSelectPerson: (uuid: string, resultIndex: number) => void
}

export function VisualizationPanel({
  activeView, onViewChange, sources, sourceMessageId, sourceSelection, mapData, mapMessageId, mapQuestion, mapPending,
  timelineData, timelineMessageId, timelineQuestion, timelinePending,
  profileData, profileSources,
  selectedPerson, networkData, networkMessageId, networkQuestion, networkPending, onSelectPerson,
}: VisualizationPanelProps) {
  const panelId = useId()
  const tabRefs = useRef<Partial<Record<VisualizationView, HTMLButtonElement | null>>>({})

  function handleTabKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    let nextIndex: number

    switch (event.key) {
      case 'ArrowRight':
        nextIndex = (index + 1) % views.length
        break
      case 'ArrowLeft':
        nextIndex = (index + views.length - 1) % views.length
        break
      case 'Home':
        nextIndex = 0
        break
      case 'End':
        nextIndex = views.length - 1
        break
      default:
        return
    }

    event.preventDefault()
    const nextView = views[nextIndex].id
    onViewChange(nextView)
    tabRefs.current[nextView]?.focus()
  }

  return (
    <section className="visualization-panel" aria-label="Visualisierungen">
      <h2 className="visualization-heading">Quellen und Visualisierungen</h2>
      <div className="visualization-tabs" role="tablist" aria-label="Ansichten">
        {views.map((view, index) => (
          <button
            key={view.id}
            ref={(tab) => {
              tabRefs.current[view.id] = tab
            }}
            type="button"
            className="visualization-tab"
            id={`${panelId}-tab-${view.id}`}
            role="tab"
            aria-selected={view.id === activeView}
            aria-controls={`${panelId}-view-${view.id}`}
            tabIndex={view.id === activeView ? 0 : -1}
            onClick={() => onViewChange(view.id)}
            onKeyDown={(event) => handleTabKeyDown(event, index)}
          >
            <FontAwesomeIcon icon={view.icon} aria-hidden="true" />
            <span>{view.label}</span>
          </button>
        ))}
      </div>

      {views.map((view) => (
        <div
          key={view.id}
          className="visualization-content"
          id={`${panelId}-view-${view.id}`}
          role="tabpanel"
          aria-labelledby={`${panelId}-tab-${view.id}`}
          tabIndex={0}
          hidden={view.id !== activeView}
        >
          {view.id === 'map' ? (
            <MapView key={mapMessageId} data={mapData} question={mapQuestion} pending={mapPending} active={activeView === 'map'} />
          ) : view.id === 'timeline' ? (
            <TimelineView
              key={timelineMessageId}
              data={timelineData}
              question={timelineQuestion}
              pending={timelinePending}
              active={activeView === 'timeline'}
              lookupRegesta={lookupTimelineRegesta}
            />
          ) : view.id === 'network' ? (
            <NetworkView key={networkMessageId} data={networkData} question={networkQuestion} pending={networkPending}
              onSelectPerson={onSelectPerson} />
          ) : view.id === 'sources' && sources.length > 0 ? (
            <SourceView
              key={sourceMessageId}
              sources={sources}
              selection={sourceSelection}
              active={activeView === view.id}
            />
          ) : view.id === 'profile' ? (
            <ProfileView sources={profileSources} externalProfiles={profileData} selectedPerson={selectedPerson} />
          ) : (
            <VisualizationPlaceholder
              icon={view.icon}
              message={view.emptyMessage}
            />
          )}
        </div>
      ))}
    </section>
  )
}
