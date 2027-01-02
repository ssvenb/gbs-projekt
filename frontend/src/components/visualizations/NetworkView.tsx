import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import type { NetworkNode, PersonNetworkResult } from '../../types/visualization'
import './NetworkView.css'

type NetworkViewProps = {
  data: PersonNetworkResult[]
  question?: string
  pending: boolean
  onSelectPerson: (uuid: string, resultIndex: number) => void
}

const CELL_WIDTH = 190
const CELL_HEIGHT = 135
const MAX_COLUMNS = 6
const MAX_DRAWN_EDGES = 300

function fullLabel(node: NetworkNode): string {
  return node.label?.trim().replace(/\s+/g, ' ') || node.uuid
}

function shortLabel(label: string): string {
  if (label.length <= 28) return label
  const firstPart = label.split(/\s*[,()]\s*/, 1)[0]
  if (firstPart.length >= 5 && firstPart.length <= 28) return firstPart
  return `${label.slice(0, 27).trimEnd()}…`
}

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
  const [availableWidth, setAvailableWidth] = useState(760)
  const [hoveredUuid, setHoveredUuid] = useState<string | null>(null)
  const [focusedUuid, setFocusedUuid] = useState<string | null>(null)
  const [selected, setSelected] = useState<{ index: number; uuid: string } | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const tooltipRef = useRef<HTMLDivElement>(null)
  const tooltipId = useId()
  const index = data[selectedIndex] ? selectedIndex : 0
  const result = data[index]
  const nodes = result?.nodes ?? []
  useEffect(() => {
    const element = scrollRef.current
    if (!element) return
    const updateWidth = () => {
      if (element.clientWidth) setAvailableWidth(element.clientWidth)
    }
    updateWidth()
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver((entries) => {
      if (entries[0]?.contentRect.width) setAvailableWidth(entries[0].contentRect.width)
    })
    observer?.observe(element)
    window.addEventListener('resize', updateWidth)
    return () => {
      observer?.disconnect()
      window.removeEventListener('resize', updateWidth)
    }
  }, [nodes.length])
  const orderedNodes = [...nodes].sort((a, b) =>
    (a.community === null ? Infinity : a.community) - (b.community === null ? Infinity : b.community)
    || (rankValue(b) ?? -1) - (rankValue(a) ?? -1)
    || (a.uuid < b.uuid ? -1 : a.uuid > b.uuid ? 1 : 0))
  const columns = Math.min(MAX_COLUMNS, Math.max(1, Math.floor(availableWidth / CELL_WIDTH)),
    Math.max(1, Math.ceil(Math.sqrt(nodes.length))))
  const width = columns * CELL_WIDTH
  const height = Math.ceil(nodes.length / columns) * CELL_HEIGHT
  const positions = new Map(orderedNodes.map((node, position) => [node.uuid, {
    x: (position % columns + 0.5) * CELL_WIDTH,
    y: (Math.floor(position / columns) + 0.38) * CELL_HEIGHT,
  }]))
  const edges = (result?.edges ?? []).filter((edge) => positions.has(edge.source) && positions.has(edge.target))
    .sort((a, b) => b.weight - a.weight || a.source.localeCompare(b.source) || a.target.localeCompare(b.target))
  const activeUuid = focusedUuid ?? hoveredUuid ?? (selected?.index === index ? selected.uuid : null)
  const activeNode = nodes.find((node) => node.uuid === activeUuid)
  const tooltipUuid = focusedUuid ?? hoveredUuid
  const tooltipNode = nodes.find((node) => node.uuid === tooltipUuid)
  const connectedEdges = activeNode ? edges.filter((edge) => edge.source === activeUuid || edge.target === activeUuid) : []
  const drawnEdges = (activeNode ? connectedEdges : edges.slice(0, Math.max(12, nodes.length * 2)))
    .slice(0, MAX_DRAWN_EDGES)
  const neighbors = new Set(connectedEdges.map((edge) => edge.source === activeUuid ? edge.target : edge.source))
  const { sizes, metric } = nodeSizes(nodes)
  const communities = [...new Set(nodes.map((node) => node.community))]
    .sort((a, b) => a === null ? 1 : b === null ? -1 : a - b)
  const totals = new Map(result?.communities.map((community) => [community.id, community.size]))
  useLayoutEffect(() => {
    const scroll = scrollRef.current
    const tooltip = tooltipRef.current
    if (!scroll || !tooltip || !tooltipUuid) return
    const positionTooltip = () => {
      const node = Array.from(scroll.querySelectorAll<HTMLButtonElement>('.network-node'))
        .find((element) => element.dataset.uuid === tooltipUuid)
      if (!node) return
      const viewportWidth = scroll.clientWidth || availableWidth
      const viewportHeight = scroll.clientHeight || Math.min(height, 500)
      const canvasOffset = Math.max(0, (viewportWidth - width) / 2)
      const anchorX = canvasOffset + parseFloat(node.style.left) + 85 - scroll.scrollLeft
      const anchorY = parseFloat(node.style.top) + 25 - scroll.scrollTop
      const tooltipWidth = Math.min(280, Math.max(80, viewportWidth - 16))
      tooltip.style.width = `${tooltipWidth}px`
      const tooltipHeight = tooltip.offsetHeight || 72
      let left = anchorX + 38
      if (left + tooltipWidth > viewportWidth - 8) left = anchorX - 38 - tooltipWidth
      left = Math.max(8, Math.min(left, viewportWidth - tooltipWidth - 8))
      let top = anchorY - 32 - tooltipHeight
      if (top < 8) top = anchorY + 58
      top = Math.max(8, Math.min(top, viewportHeight - tooltipHeight - 8))
      tooltip.style.left = `${left}px`
      tooltip.style.top = `${top}px`
    }
    positionTooltip()
    scroll.addEventListener('scroll', positionTooltip, { passive: true })
    return () => scroll.removeEventListener('scroll', positionTooltip)
  }, [tooltipUuid, availableWidth, width, height, index])

  return (
    <div className="network-view">
      {question && <p className="network-question"><strong>Frage</strong> {question}</p>}
      {data.length > 1 && (
        <label className="network-picker">
          Netzwerkergebnis
          <select value={index} onChange={(event) => {
            setHoveredUuid(null)
            setFocusedUuid(null)
            setSelectedIndex(Number(event.target.value))
          }}>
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
            {nodes.length} von {result.stats.persons} Personen · {edges.length} Beziehungen · Knotengröße: {metric}
          </p>
          <div className="network-viewport">
            <div className="network-scroll" ref={scrollRef}>
              <div className="network-canvas" style={{ width, height }}>
              <svg width={width} height={height} aria-hidden="true" className="network-edges">
                {drawnEdges.map((edge) => {
                  const source = positions.get(edge.source)!
                  const target = positions.get(edge.target)!
                  return <line key={`${edge.source}-${edge.target}`} className={activeNode ? 'network-edge-active' : ''}
                    x1={source.x} y1={source.y}
                    x2={target.x} y2={target.y} strokeWidth={Math.min(4, 1 + Math.log1p(edge.weight))} />
                })}
              </svg>
              {orderedNodes.map((node) => {
                const position = positions.get(node.uuid)!
                const size = sizes.get(node.uuid)!
                const label = fullLabel(node)
                return (
                  <button key={node.uuid} type="button" className="network-node" data-uuid={node.uuid}
                    data-emphasis={activeNode ? node.uuid === activeUuid ? 'active' : neighbors.has(node.uuid) ? 'connected' : 'dimmed' : undefined}
                    style={{ left: position.x - 85, top: position.y - 25 }}
                    aria-label={`Steckbrief öffnen: ${label} (${node.uuid})`}
                    aria-describedby={tooltipUuid === node.uuid ? tooltipId : undefined}
                    onMouseEnter={() => setHoveredUuid(node.uuid)}
                    onMouseLeave={() => setHoveredUuid(null)}
                    onFocus={() => setFocusedUuid(node.uuid)}
                    onBlur={() => setFocusedUuid(null)}
                    onClick={() => { setSelected({ index, uuid: node.uuid }); onSelectPerson(node.uuid, index) }}>
                    <span className="network-node-mark" aria-hidden="true">
                      <span className="network-node-circle" style={{ width: size, height: size,
                        backgroundColor: communityColor(node.community) }} />
                    </span>
                    <span className="network-node-label">{shortLabel(label)}</span>
                  </button>
                )
              })}
              </div>
            </div>
            {tooltipNode && <div ref={tooltipRef} className="network-tooltip" id={tooltipId} role="tooltip">
              <strong>{fullLabel(tooltipNode)}</strong>
              <span>{connectedEdges.length} direkte Verbindungen im angezeigten Netz</span>
            </div>}
          </div>
          {edges.length > drawnEdges.length && <p className="network-summary">
            {activeNode ? `${drawnEdges.length} von ${connectedEdges.length} direkten Verbindungen` :
              `Die ${drawnEdges.length} stärksten von ${edges.length} Beziehungen`} sind eingezeichnet.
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
