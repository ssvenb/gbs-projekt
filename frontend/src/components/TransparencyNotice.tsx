import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

const SEEN_KEY = 'regesta-chatbot.transparency-seen'

function showOnFirstVisit() {
  try { return window.localStorage.getItem(SEEN_KEY) !== 'true' }
  catch { return true }
}

export function TransparencyNotice({ model }: { model: string | null }) {
  const [open, setOpen] = useState(showOnFirstVisit)
  const dialog = useRef<HTMLDialogElement>(null)
  const entry = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!open) return
    const node = dialog.current!
    const returnFocus = entry.current
    node.showModal()
    node.querySelector<HTMLButtonElement>('button')?.focus()
    return () => {
      node.close()
      returnFocus?.focus()
    }
  }, [open])

  function closeNotice() {
    try { window.localStorage.setItem(SEEN_KEY, 'true') }
    catch { /* The notice can still be closed when storage is unavailable. */ }
    setOpen(false)
  }

  return (
    <>
      <div className="transparency-note">
        <span>KI-generierte Antworten können Fehler enthalten.</span>{' '}
        <button ref={entry} type="button" onClick={() => setOpen(true)}>Mehr erfahren</button>
      </div>
      {open && createPortal(
        <dialog ref={dialog} className="transparency-dialog" aria-labelledby="transparency-title"
          aria-describedby="transparency-description"
          onCancel={(event) => { event.preventDefault(); closeNotice() }}
          onKeyDown={(event) => { if (event.key === 'Escape') { event.preventDefault(); closeNotice() } }}>
          <h2 id="transparency-title">KI-Transparenz</h2>
          <div id="transparency-description">
            <p>Diese Antworten werden von einer KI erzeugt. Sie können Fehler enthalten und müssen anhand der Quellen geprüft werden.</p>
            <p><strong>Aktives Modell:</strong> {model ?? 'nicht verfügbar'}</p>
            <p><strong>Datenquellen:</strong> Regesta Imperii und LLM-Ergänzung; als externe Quelle Wikidata.</p>
          </div>
          <button type="button" onClick={closeNotice}>Verstanden</button>
        </dialog>, document.body,
      )}
    </>
  )
}
