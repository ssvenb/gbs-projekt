import { useState } from 'react'
import type { NetworkNode, PersonNetworkResult } from '../../types/visualization'
import './NetworkView.css'

type NetworkViewProps = {
  data: PersonNetworkResult[]
  question?: string
  pending: boolean
  onSelectPerson: (uuid: string, resultIndex: number) => void
}

const CELL_WIDTH = 150
const CELL_HEIGHT = 125
const MAX_COLUMNS = 8
const MAX_DRAWN_EDGES = 300

function communityColor(id: number | null): string {
  if (id === null || !Number.isFinite(id)) return '#64748b'
  const hue = ((Math.trunc(id) * 137.508) % 360 + 360) % 360
  return `hsl(${hue.toFixed(1)} 62% 42%)`
}

function rankValue(node: NetworkNode): number | null {
  return typeof node.pagerank === 'number' && Number.isFinite(node.pagerank) && node.pagerank >= 0
    ? node.pagerank : null
}

function nodeSizes(nodes: NetworkNode[]): { sizes: Map<string, number>; metric: string } {
  const usePageRank = nodes.some((node) => rankValue(node) !== null)
  const metric = usePageRank ? 'PageRank' : 'Anzahl Kontakte'
  const scores = nodes.map((node) => usePageRank ? rankValue(node) :
    typeof node.degree === 'number' && Number.isFinite(node.degree) && node.degree >= 0 ? node.degree : null)
  const valid = scores.filter((score): score is number => score !== null)
  const low = Math.min(...valid)
  const high = Math.max(...valid)
  return {
    metric,
    sizes: new Map(nodes.map((node, index) => {
      const score = scores[index]
      const fraction = score === null ? 0 : high === low ? 0.5 :
        (Math.log1p(score) - Math.log1p(low)) / (Math.log1p(high) - Math.log1p(low))
      return [node.uuid, Math.round(20 + 30 * Math.sqrt(fraction))]
    })),
  }
}

export function NetworkView({ data, question, pending, onSelectPerson }: NetworkViewProps) {
  const [selectedIndex, setSelectedIndex] = useState(0)
  const index = data[selectedIndex] ? selectedIndex : 0
  const result = data[index]
  const nodes = result?.nodes ?? []
  const columns = Math.min(MAX_COLUMNS, Math.max(1, Math.ceil(Math.sqrt(nodes.length))))
  const width = columns * CELL_WIDTH
  const height = Math.ceil(nodes.length / columns) * CELL_HEIGHT
  const positions = new Map(nodes.map((node, position) => [node.uuid, {
    x: (position % columns + 0.5) * CELL_WIDTH,
    y: (Math.floor(position / columns) + 0.4) * CELL_HEIGHT,
  }]))
  const edges = (result?.edges ?? []).filter((edge) => positions.has(edge.source) && positions.has(edge.target))
    .sort((a, b) => b.weight - a.weight || a.source.localeCompare(b.source) || a.target.localeCompare(b.target))
  const drawnEdges = edges.slice(0, MAX_DRAWN_EDGES)
  const { sizes, metric } = nodeSizes(nodes)
  const communities = [...new Set(nodes.map((node) => node.community))]
    .sort((a, b) => a === null ? 1 : b === null ? -1 : a - b)
  const totals = new Map(result?.communities.map((community) => [community.id, community.size]))

  return (
    <div className="network-view">
      {question && <p className="network-question"><strong>Frage</strong> {question}</p>}
      {data.length > 1 && (
        <label className="network-picker">
          Netzwerkergebnis
          <select value={index} onChange={(event) => setSelectedIndex(Number(event.target.value))}>
            {data.map((network, position) => (
              <option value={position} key={position}>
                {position + 1} · {network.query.heft ? `Heft ${network.query.heft}` : 'Alle Hefte'} · {network.nodes.length} Personen
              </option>
            ))}
          </select>
        </label>
      )}
      {nodes.length ? (
        <>
          <p className="network-summary">
            {nodes.length} von {result.stats.persons} Personen · {edges.length} angezeigte Beziehungen · Knotengröße: {metric}
          </p>
          <div className="network-scroll">
            <div className="network-canvas" style={{ width, height }}>
              <svg width={width} height={height} aria-hidden="true" className="network-edges">
                {drawnEdges.map((edge) => {
                  const source = positions.get(edge.source)!
                  const target = positions.get(edge.target)!
                  return <line key={`${edge.source}-${edge.target}`} x1={source.x} y1={source.y}
                    x2={target.x} y2={target.y} strokeWidth={Math.min(4, 1 + Math.log1p(edge.weight))} />
                })}
              </svg>
              {nodes.map((node) => {
                const position = positions.get(node.uuid)!
                const size = sizes.get(node.uuid)!
                const label = node.label?.trim() || node.uuid
                return (
                  <button key={node.uuid} type="button" className="network-node" data-uuid={node.uuid}
                    style={{ left: position.x - 65, top: position.y - 25 }}
                    aria-label={`Steckbrief öffnen: ${label} (${node.uuid})`}
                    onClick={() => onSelectPerson(node.uuid, index)}>
                    <span className="network-node-mark" aria-hidden="true">
                      <span className="network-node-circle" style={{ width: size, height: size,
                        backgroundColor: communityColor(node.community) }} />
                    </span>
                    <span className="network-node-label">{label}</span>
                  </button>
                )
              })}
            </div>
          </div>
          {edges.length > drawnEdges.length && <p className="network-summary">
            Die {drawnEdges.length} stärksten von {edges.length} Beziehungen sind eingezeichnet.
          </p>}
          <div className="network-legend" aria-label="Community-Legende">
            <strong>Communities</strong>
            <ul>{communities.map((community) => (
              <li key={community ?? 'missing'}>
                <span className="network-legend-dot" style={{ backgroundColor: communityColor(community) }} />
                {community === null ? 'Ohne Community' : `Community ${community}`}
                {community !== null && totals.has(community) && ` · ${totals.get(community)} Personen`}
              </li>
            ))}</ul>
          </div>
        </>
      ) : <p>{pending ? 'Das Personennetzwerk wird erstellt …' : 'Keine Personenbeziehungen verfügbar.'}</p>}
    </div>
  )
}
