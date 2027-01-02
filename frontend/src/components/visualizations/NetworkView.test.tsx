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

  it('uses a short visible label and reveals the full one on hover and keyboard focus', () => {
    const label = 'Friedrich III. (römisch-deutscher Kaiser und Herrscher)'
    const data = { ...personNetwork, nodes: [{ ...personNetwork.nodes[0], label }, personNetwork.nodes[1]] }
    const { container } = render(<NetworkView data={[data]} pending={false} onSelectPerson={vi.fn()} />)
    const node = container.querySelector('[data-uuid="person-a"]') as HTMLButtonElement
    const canvas = container.querySelector('.network-canvas') as HTMLElement
    const canvasSize = [canvas.style.width, canvas.style.height]
    expect(within(node).getByText('Friedrich III.')).toBeTruthy()
    expect(within(node).queryByText(label)).toBeNull()
    expect(node.getAttribute('aria-label')).toContain(label)
    expect(screen.queryByRole('tooltip')).toBeNull()
    fireEvent.mouseEnter(node)
    const tooltip = screen.getByRole('tooltip')
    expect(within(tooltip).getByText(label)).toBeTruthy()
    expect(within(tooltip).getByText('1 direkte Verbindungen im angezeigten Netz')).toBeTruthy()
    expect(node.getAttribute('aria-describedby')).toBe(tooltip.id)
    expect([canvas.style.width, canvas.style.height]).toEqual(canvasSize)
    fireEvent.mouseMove(node, { clientX: 300, clientY: 200 })
    expect(screen.getByRole('tooltip')).toBe(tooltip)
    fireEvent.mouseLeave(node)
    expect(screen.queryByRole('tooltip')).toBeNull()
    fireEvent.focus(node)
    expect(within(screen.getByRole('tooltip')).getByText(label)).toBeTruthy()
    fireEvent.mouseLeave(node)
    expect(screen.getByRole('tooltip')).toBeTruthy()
    fireEvent.blur(node)
    expect(screen.queryByRole('tooltip')).toBeNull()
  })

  it('keeps the tooltip inside a narrow visible graph viewport', () => {
    const { container } = render(<NetworkView data={[personNetwork]} pending={false} onSelectPerson={vi.fn()} />)
    const scroll = container.querySelector('.network-scroll') as HTMLElement
    Object.defineProperties(scroll, {
      clientWidth: { configurable: true, value: 320 },
      clientHeight: { configurable: true, value: 160 },
    })
    fireEvent.resize(window)
    fireEvent.mouseEnter(container.querySelector('[data-uuid="person-a"]') as HTMLButtonElement)
    const tooltip = screen.getByRole('tooltip') as HTMLElement
    expect(parseFloat(tooltip.style.left)).toBeGreaterThanOrEqual(8)
    expect(parseFloat(tooltip.style.left) + parseFloat(tooltip.style.width)).toBeLessThanOrEqual(312)
    expect(parseFloat(tooltip.style.top)).toBeGreaterThanOrEqual(8)
    expect(parseFloat(tooltip.style.top) + 72).toBeLessThanOrEqual(152)
  })

  it('places nodes deterministically and highlights only immediate connections', () => {
    const third = { ...personNetwork.nodes[0], uuid: 'person-c', label: 'Dritte Person', community: 7 }
    const data = { ...personNetwork, nodes: [...personNetwork.nodes, third],
      edges: [...personNetwork.edges, { ...personNetwork.edges[0], source: 'person-b', target: 'person-c' }] }
    const select = vi.fn()
    const { container, rerender } = render(<NetworkView data={[data]} pending={false} onSelectPerson={select} />)
    const position = (uuid: string) => {
      const style = (container.querySelector(`[data-uuid="${uuid}"]`) as HTMLElement).style
      return [style.left, style.top]
    }
    const before = data.nodes.map((node) => position(node.uuid))
    rerender(<NetworkView data={[{ ...data, nodes: [...data.nodes].reverse() }]} pending={false} onSelectPerson={select} />)
    expect(data.nodes.map((node) => position(node.uuid))).toEqual(before)
    const first = container.querySelector('[data-uuid="person-a"]') as HTMLButtonElement
    fireEvent.focus(first)
    expect(container.querySelectorAll('svg line')).toHaveLength(1)
    expect(container.querySelector('svg line')?.classList.contains('network-edge-active')).toBe(true)
    expect((container.querySelector('[data-uuid="person-b"]') as HTMLElement).dataset.emphasis).toBe('connected')
    expect((container.querySelector('[data-uuid="person-c"]') as HTMLElement).dataset.emphasis).toBe('dimmed')
    fireEvent.blur(first)
    fireEvent.click(first)
    expect(select).toHaveBeenCalledWith('person-a', 0)
    expect(container.querySelectorAll('svg line')).toHaveLength(1)
  })

  it('fits a narrow viewport into one column', () => {
    const { container, rerender } = render(<NetworkView data={[]} pending onSelectPerson={vi.fn()} />)
    rerender(<NetworkView data={[personNetwork]} pending={false} onSelectPerson={vi.fn()} />)
    const scroll = container.querySelector('.network-scroll') as HTMLElement
    Object.defineProperty(scroll, 'clientWidth', { configurable: true, value: 320 })
    fireEvent.resize(window)
    expect((container.querySelector('.network-canvas') as HTMLElement).style.width).toBe('190px')
    const a = container.querySelector('[data-uuid="person-a"]') as HTMLElement
    const b = container.querySelector('[data-uuid="person-b"]') as HTMLElement
    expect(a.style.left).toBe(b.style.left)
    expect(a.style.top).not.toBe(b.style.top)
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
    expect(container.querySelectorAll('svg line')).toHaveLength(200)
    expect(screen.getByText(/200 stärksten von 500 Beziehungen/)).toBeTruthy()
    expect(container.querySelectorAll('svg line').length).toBeLessThanOrEqual(300)
  })

  it('keeps the 300-edge ceiling when a selected node has more direct edges', () => {
    const nodes = Array.from({ length: 302 }, (_, i) => ({ ...personNetwork.nodes[0], uuid: `p-${i}` }))
    const edges = nodes.slice(1).map((node) => ({ ...personNetwork.edges[0], source: 'p-0', target: node.uuid }))
    const { container } = render(<NetworkView data={[{ ...personNetwork, nodes, edges }]} pending={false} onSelectPerson={vi.fn()} />)
    fireEvent.click(container.querySelector('[data-uuid="p-0"]') as HTMLButtonElement)
    expect(container.querySelectorAll('svg line')).toHaveLength(300)
    expect(screen.getByText(/300 von 301 direkten Verbindungen/)).toBeTruthy()
  })
})
