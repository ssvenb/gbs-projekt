import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import type { AgentStep } from '../types/chat'
import { AgentActivity } from './AgentActivity'

const steps: AgentStep[] = [1, 2, 3, 4].map((round) => ({
  round, reasoning: `Gedanke ${round}`, activities: round === 1 ? [{
    id: 'tool-1', toolName: 'search_regesta', arguments: { heft: '4' }, status: 'success', summary: { total: 1 },
  }] : [],
}))

afterEach(cleanup)

it('shows a compact step count and collapses automatically when streaming completes', () => {
  const view = render(<AgentActivity steps={steps} isStreaming />)
  const section = document.querySelector<HTMLDetailsElement>('.agent-activity')!
  expect(section.open).toBe(true)
  expect(screen.getByText('Agent-Aktivität · 4 Schritte')).toBeTruthy()
  expect(section.querySelectorAll('.agent-step')).toHaveLength(4)
  view.rerender(<AgentActivity steps={steps} isStreaming={false} />)
  expect(section.open).toBe(false)
  expect(section.querySelector('summary')?.textContent).toContain('Agent-Aktivität · 4 Schritte')
})

it('keeps a manual collapse during streaming and a manual expansion after completion', () => {
  const view = render(<AgentActivity steps={steps} isStreaming />)
  const section = document.querySelector<HTMLDetailsElement>('.agent-activity')!
  fireEvent.click(section.querySelector('summary')!)
  expect(section.open).toBe(false)
  view.rerender(<AgentActivity steps={steps.slice(0, 3)} isStreaming />)
  expect(section.open).toBe(false)
  view.rerender(<AgentActivity steps={steps} isStreaming={false} />)
  expect(section.open).toBe(false)
  fireEvent.click(section.querySelector('summary')!)
  expect(section.open).toBe(true)
  view.rerender(<AgentActivity steps={steps.slice(0, 2)} isStreaming={false} />)
  expect(section.open).toBe(true)
  const firstStep = section.querySelector<HTMLDetailsElement>('.agent-step')!
  fireEvent.click(firstStep.querySelector('summary')!)
  expect(firstStep.open).toBe(true)
  const tool = firstStep.querySelector<HTMLDetailsElement>('.agent-tool-details')!
  fireEvent.click(tool.querySelector('summary')!)
  expect(tool.open).toBe(true)
  fireEvent.click(tool.querySelector('summary')!)
  expect(tool.open).toBe(false)
})
