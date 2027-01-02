import { useEffect, useRef, useState, type CSSProperties, type PointerEvent, type ReactNode } from 'react'

const STORAGE_KEY = 'regesta-chatbot.workspace-split'
const DEFAULT_RATIO = 1.1 / 2.1
const DIVIDER_WIDTH = 8
const MIN_PANEL_WIDTH = 320

function readSplitRatio(): number {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY)
    if (stored === null) return DEFAULT_RATIO
    const ratio = Number(stored)
    return Number.isFinite(ratio) && ratio >= 0.1 && ratio <= 0.9 ? ratio : DEFAULT_RATIO
  } catch {
    return DEFAULT_RATIO
  }
}

function saveSplitRatio(ratio: number) {
  try { window.localStorage.setItem(STORAGE_KEY, String(ratio)) }
  catch { /* Keep the current layout when storage is unavailable. */ }
}

export function ResizableWorkspace({ children }: { children: [ReactNode, ReactNode] }) {
  const workspace = useRef<HTMLElement>(null)
  const activePointer = useRef<number | null>(null)
  const previousSelection = useRef('')
  const previousCursor = useRef('')
  const [ratio, setRatio] = useState(readSplitRatio)
  const ratioRef = useRef(ratio)
  const [width, setWidth] = useState(0)
  const available = Math.max(0, width - DIVIDER_WIDTH)
  const minRatio = available ? Math.min(0.5, MIN_PANEL_WIDTH / available) : 0
  const displayedRatio = Math.max(minRatio, Math.min(1 - minRatio, ratio))

  useEffect(() => {
    const element = workspace.current!
    const updateWidth = () => setWidth(element.getBoundingClientRect().width)
    updateWidth()
    if (typeof ResizeObserver !== 'undefined') {
      const observer = new ResizeObserver(updateWidth)
      observer.observe(element)
      return () => observer.disconnect()
    }
    window.addEventListener('resize', updateWidth)
    return () => window.removeEventListener('resize', updateWidth)
  }, [])

  useEffect(() => () => {
    if (activePointer.current !== null) {
      document.body.style.userSelect = previousSelection.current
      document.body.style.cursor = previousCursor.current
    }
  }, [])

  function updateRatio(next: number) {
    const clamped = Math.max(minRatio, Math.min(1 - minRatio, next))
    ratioRef.current = clamped
    setRatio(clamped)
  }

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0 || activePointer.current !== null || !width) return
    activePointer.current = event.pointerId
    event.currentTarget.setPointerCapture(event.pointerId)
    previousSelection.current = document.body.style.userSelect
    previousCursor.current = document.body.style.cursor
    document.body.style.userSelect = 'none'
    document.body.style.cursor = 'col-resize'
    event.preventDefault()
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    if (activePointer.current !== event.pointerId) return
    const rect = workspace.current!.getBoundingClientRect()
    updateRatio((event.clientX - rect.left - DIVIDER_WIDTH / 2) / (rect.width - DIVIDER_WIDTH))
  }

  function finishDrag(event: PointerEvent<HTMLDivElement>) {
    if (activePointer.current !== event.pointerId) return
    activePointer.current = null
    document.body.style.userSelect = previousSelection.current
    document.body.style.cursor = previousCursor.current
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId)
    saveSplitRatio(ratioRef.current)
  }

  return (
    <main ref={workspace} className="workspace" style={width ? { '--chat-width': `${Math.round(available * displayedRatio * 100) / 100}px` } as CSSProperties : undefined}>
      {children[0]}
      <div className="workspace-divider" role="separator" aria-label="Breite von Chat und Visualisierung ändern"
        aria-orientation="vertical" aria-valuemin={Math.round(minRatio * 100)} aria-valuemax={Math.round((1 - minRatio) * 100)}
        aria-valuenow={Math.round(displayedRatio * 100)} tabIndex={0}
        onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={finishDrag}
        onPointerCancel={finishDrag} onLostPointerCapture={finishDrag}
        onKeyDown={(event) => {
          if (!available || (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight' && event.key !== 'Home' && event.key !== 'End')) return
          event.preventDefault()
          const step = (event.shiftKey ? 50 : 20) / available
          updateRatio(event.key === 'Home' ? minRatio : event.key === 'End' ? 1 - minRatio
            : displayedRatio + (event.key === 'ArrowRight' ? step : -step))
          saveSplitRatio(ratioRef.current)
        }} />
      {children[1]}
    </main>
  )
}
