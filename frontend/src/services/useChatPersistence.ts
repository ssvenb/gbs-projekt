import { useEffect, useRef } from 'react'
import { CHAT_STORAGE_KEY, STORAGE_WARNING, type ChatSnapshot } from './chatStorage'

export function useChatPersistence(snapshot: ChatSnapshot, disabled: boolean, warn: (message: string) => void) {
  const latest = useRef(snapshot)
  const stopped = useRef(disabled)
  const dirty = useRef(false)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const previousBoundary = useRef('')

  useEffect(() => {
    function flush() {
      if (timer.current !== null) clearTimeout(timer.current)
      timer.current = null
      if (!dirty.current || stopped.current) return
      try {
        window.localStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(latest.current))
        dirty.current = false
      } catch {
        stopped.current = true
        warn(STORAGE_WARNING)
      }
    }
    const onHide = () => flush()
    window.addEventListener('pagehide', onHide)
    // A fixed interval, rather than a reset-on-token debounce, bounds checkpoint latency.
    const interval = setInterval(flush, 1000)
    return () => {
      window.removeEventListener('pagehide', onHide)
      clearInterval(interval)
      flush()
    }
  }, [warn])

  useEffect(() => {
    latest.current = snapshot
    dirty.current = true
    // Creation, selection, deletion, and request completion bypass the streaming interval.
    const boundary = JSON.stringify([snapshot.activeId, snapshot.chats.map((c) => [c.id, c.title, c.titleOrigin, c.isLoading,
      c.messages.at(-1)?.completionStatus])])
    if (boundary !== previousBoundary.current && !stopped.current) {
      previousBoundary.current = boundary
      if (timer.current !== null) clearTimeout(timer.current)
      timer.current = setTimeout(() => {
        timer.current = null
        if (stopped.current) return
        try {
          window.localStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(latest.current))
          dirty.current = false
        } catch {
          stopped.current = true
          warn(STORAGE_WARNING)
        }
      }, 0)
    }
  }, [snapshot, warn])
}
