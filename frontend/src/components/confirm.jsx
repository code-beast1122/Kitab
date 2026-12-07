import { useCallback, useEffect, useRef, useState } from 'react'
import { Button } from './ui.jsx'

/*
  A replacement for window.confirm().

  The browser's own dialog is a grey OS box with "127.0.0.1:8417 says" on it,
  which looks nothing like the rest of the app. This is the same idea in the
  app's own skin, and it still returns a promise so calling code reads the
  same way:

      if (!(await confirm({ ... }))) return
*/
export function useConfirm() {
  const [request, setRequest] = useState(null)

  const confirm = useCallback(
    (options) => new Promise((resolve) => setRequest({ ...options, resolve })),
    [],
  )

  const close = (answer) => {
    request?.resolve(answer)
    setRequest(null)
  }

  const dialog = request ? <ConfirmDialog {...request} onClose={close} /> : null

  return [confirm, dialog]
}

function ConfirmDialog({ title, body, confirmLabel = 'Delete', destructive = true, onClose }) {
  const confirmRef = useRef(null)

  // Enter confirms, Escape cancels -- same reflexes as the native dialog
  useEffect(() => {
    confirmRef.current?.focus()
    const onKey = (e) => {
      if (e.key === 'Escape') { e.preventDefault(); onClose(false) }
      if (e.key === 'Enter') { e.preventDefault(); onClose(true) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-black/50 p-6"
      onClick={() => onClose(false)}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        role="alertdialog"
        aria-modal="true"
        className="w-full max-w-sm overflow-hidden rounded-2xl border border-line
                   bg-surface shadow-xl"
      >
        <div className="px-5 pt-5 pb-4">
          <h2 className="font-serif text-lg text-ink">{title}</h2>
          {body && (
            <p className="mt-2 text-sm leading-relaxed text-muted">{body}</p>
          )}
        </div>

        <div className="flex justify-end gap-2 border-t border-line bg-paper px-5 py-3">
          <Button variant="outline" onClick={() => onClose(false)}>Cancel</Button>
          <Button
            ref={confirmRef}
            variant={destructive ? 'destructive' : 'primary'}
            onClick={() => onClose(true)}
          >
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  )
}
