import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { personNetwork } from '../../test/networkFixture'
import { NetworkView } from './NetworkView'

afterEach(cleanup)

describe('person network', () => {
  it('draws relationships, scales PageRank, colors communities and selects by UUID', () => {
    const select = vi.fn()
    const { container } = render(<NetworkView data={[personNetwork]} pending={false} onSelectPerson={select} />)
    const a = container.querySelector('[data-uuid="person-a"]') as HTMLButtonElement
    const b = container.querySelector('[data-uuid="person-b"]') as HTMLButtonElement
    expect(container.querySelectorAll('svg line')).toHaveLength(1)
    expect(Number((a.querySelector('.network-node-circle') as HTMLElement).style.width.replace('px', '')))
      .toBeGreaterThan(Number((b.querySelector('.network-node-circle') as HTMLElement).style.width.replace('px', '')))
    expect((a.querySelector('.network-node-circle') as HTMLElement).style.backgroundColor)
      .not.toBe((b.querySelector('.network-node-circle') as HTMLElement).style.backgroundColor)
    expect(within(screen.getByLabelText('Community-Legende')).getByText(/Community 2/)).toBeTruthy()
    b.focus()
    expect(document.activeElement).toBe(b)
    fireEvent.keyDown(b, { key: 'Enter' })
    fireEvent.click(b)
    expect(select).toHaveBeenCalledWith('person-b', 0)
    expect(b.tagName).toBe('BUTTON')
  })

  it('uses degree when PageRank is absent and handles missing communities', () => {
    const data = { ...personNetwork, nodes: personNetwork.nodes.map((node) => ({
      ...node, pagerank: null, community: null,
    })) }
    const { container } = render(<NetworkView data={[data]} pending={false} onSelectPerson={vi.fn()} />)
    expect(screen.getByText(/Knotengröße: Anzahl Kontakte/)).toBeTruthy()
    expect(screen.getByText('Ohne Community')).toBeTruthy()
    const a = container.querySelector('[data-uuid="person-a"] .network-node-circle') as HTMLElement
    const b = container.querySelector('[data-uuid="person-b"] .network-node-circle') as HTMLElement
    expect(Number(b.style.width.replace('px', ''))).toBeGreaterThan(Number(a.style.width.replace('px', '')))
  })

  it('shows empty state and bounds line rendering for larger networks', () => {
    const { container, rerender } = render(<NetworkView data={[]} pending={false} onSelectPerson={vi.fn()} />)
    expect(screen.getByText('Keine Personenbeziehungen verfügbar.')).toBeTruthy()
    const nodes = Array.from({ length: 100 }, (_, i) => ({ ...personNetwork.nodes[0], uuid: `p-${i}`, label: `Person ${i}` }))
    const edges = Array.from({ length: 500 }, (_, i) => ({ ...personNetwork.edges[0], source: `p-${i % 100}`,
      target: `p-${(i + 1) % 100}`, weight: i + 1 }))
    rerender(<NetworkView data={[{ ...personNetwork, nodes, edges }]} pending={false} onSelectPerson={vi.fn()} />)
    expect(container.querySelectorAll('.network-node')).toHaveLength(100)
    expect(container.querySelectorAll('svg line')).toHaveLength(300)
    expect(screen.getByText(/300 stärksten von 500 Beziehungen/)).toBeTruthy()
  })
})
