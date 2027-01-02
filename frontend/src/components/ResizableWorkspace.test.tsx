import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ResizableWorkspace } from './ResizableWorkspace'

const KEY = 'regesta-chatbot.workspace-split'
const rect = { left: 0, width: 1000, right: 1000, top: 0, bottom: 600, height: 600, x: 0, y: 0, toJSON: () => ({}) }

function showWorkspace() {
  return render(<ResizableWorkspace><section>Chat</section><section>Ansicht</section></ResizableWorkspace>)
}

beforeEach(() => {
  const values = new Map<string, string>()
  vi.stubGlobal('localStorage', {
    getItem: vi.fn((key: string) => values.get(key) ?? null),
    setItem: vi.fn((key: string, value: string) => values.set(key, value)),
  })
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue(rect as DOMRect)
  Object.defineProperties(Element.prototype, {
    setPointerCapture: { configurable: true, value: vi.fn() },
    hasPointerCapture: { configurable: true, value: vi.fn().mockReturnValue(true) },
    releasePointerCapture: { configurable: true, value: vi.fn() },
  })
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  for (const name of ['setPointerCapture', 'hasPointerCapture', 'releasePointerCapture']) Reflect.deleteProperty(Element.prototype, name)
  document.body.style.userSelect = ''
  document.body.style.cursor = ''
})

it('drags with pointer capture, prevents selection and restores the saved ratio', () => {
  const view = showWorkspace()
  const divider = screen.getByRole('separator')
  const workspace = divider.parentElement!
  fireEvent.pointerDown(divider, { button: 0, pointerId: 7 })
  expect(Element.prototype.setPointerCapture).toHaveBeenCalledWith(7)
  expect(document.body.style.userSelect).toBe('none')
  fireEvent.pointerMove(divider, { pointerId: 7, clientX: 600 })
  expect(workspace.style.getPropertyValue('--chat-width')).toBe('596px')
  fireEvent.pointerUp(divider, { pointerId: 7 })
  expect(Element.prototype.releasePointerCapture).toHaveBeenCalledWith(7)
  expect(document.body.style.userSelect).toBe('')
  expect(Number(localStorage.getItem(KEY))).toBeCloseTo(596 / 992)
  view.unmount()
  showWorkspace()
  expect(screen.getByRole('separator').parentElement!.style.getPropertyValue('--chat-width')).toBe('596px')
})

it('clamps both panels and supports arrow, Home and End keys', () => {
  showWorkspace()
  const divider = screen.getByRole('separator')
  const workspace = divider.parentElement!
  fireEvent.keyDown(divider, { key: 'Home' })
  expect(workspace.style.getPropertyValue('--chat-width')).toBe('320px')
  fireEvent.keyDown(divider, { key: 'End' })
  expect(workspace.style.getPropertyValue('--chat-width')).toBe('672px')
  fireEvent.keyDown(divider, { key: 'ArrowLeft', shiftKey: true })
  expect(workspace.style.getPropertyValue('--chat-width')).toBe('622px')
  expect(divider.getAttribute('aria-valuenow')).toBe('63')
  expect(Number(localStorage.getItem(KEY))).toBeCloseTo(622 / 992)
})

it('rejects invalid stored ratios and ignores other pointer IDs', () => {
  localStorage.setItem(KEY, 'Infinity')
  showWorkspace()
  const divider = screen.getByRole('separator')
  expect(Number.parseFloat(divider.parentElement!.style.getPropertyValue('--chat-width'))).toBeCloseTo(992 * 1.1 / 2.1)
  fireEvent.pointerDown(divider, { button: 0, pointerId: 1 })
  fireEvent.pointerMove(divider, { pointerId: 2, clientX: 700 })
  expect(Number.parseFloat(divider.parentElement!.style.getPropertyValue('--chat-width'))).toBeCloseTo(992 * 1.1 / 2.1)
  fireEvent.pointerCancel(divider, { pointerId: 1 })
  expect(document.body.style.userSelect).toBe('')
})

it('reclamps a saved ratio when the workspace becomes narrower', () => {
  localStorage.setItem(KEY, '0.9')
  showWorkspace()
  const workspace = screen.getByRole('separator').parentElement!
  expect(workspace.style.getPropertyValue('--chat-width')).toBe('672px')
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ ...rect, width: 700, right: 700 } as DOMRect)
  fireEvent(window, new Event('resize'))
  expect(workspace.style.getPropertyValue('--chat-width')).toBe('372px')
})
