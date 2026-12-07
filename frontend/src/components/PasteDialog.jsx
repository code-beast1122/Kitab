import { useEffect, useRef, useState } from 'react'
import { Button, Icon, Spinner } from './ui.jsx'

/*
  Paste text in as a source.

  The escape hatch for everything Kitab cannot read on its own: a video with
  captions turned off, a page behind a login, a scanned PDF typed out by hand.
*/
export default function PasteDialog({ onAdd, onClose }) {
  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const bodyRef = useRef(null)

  useEffect(() => { bodyRef.current?.focus() }, [])

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape' && !busy) onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose, busy])

  async function submit(e) {
    e.preventDefault()
    if (!content.trim() || busy) return
    setBusy(true)
    setError(null)
    try {
      await onAdd(title, content)
      onClose()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  const words = content.trim() ? content.trim().split(/\s+/).length : 0

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-6"
         onClick={() => !busy && onClose()}>
      <form
        onClick={(e) => e.stopPropagation()}
        onSubmit={submit}
        className="flex h-full max-h-[80vh] w-full max-w-2xl flex-col overflow-hidden
                   rounded-2xl border border-line bg-surface shadow-xl"
      >
        <div className="flex items-center gap-2 border-b border-line px-4 py-3">
          <Icon.Paste className="shrink-0 text-muted" />
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Title (optional)"
            className="min-w-0 flex-1 bg-transparent font-serif text-lg text-ink outline-none
                       placeholder:text-muted/50"
          />
          <button type="button" onClick={onClose}
                  className="rounded p-1 text-muted hover:bg-raised hover:text-ink">
            <Icon.X />
          </button>
        </div>

        <textarea
          ref={bodyRef}
          value={content}
          onChange={(e) => setContent(e.target.value)}
          placeholder="Paste your text here..."
          className="min-h-0 flex-1 resize-none bg-transparent px-6 py-5 text-sm leading-relaxed
                     text-ink outline-none placeholder:text-muted/50"
        />

        {error && (
          <p className="mx-4 mb-2 rounded-lg border border-danger/30 bg-danger/5 px-3 py-2
                        text-xs text-danger">
            {error}
          </p>
        )}

        <div className="flex items-center gap-3 border-t border-line px-4 py-3">
          <span className="text-[11px] text-muted">
            {busy ? <span className="inline-flex items-center gap-1.5"><Spinner /> Embedding...</span>
                  : `${words} ${words === 1 ? 'word' : 'words'}`}
          </span>
          <div className="ml-auto flex gap-2">
            <Button type="button" variant="outline" onClick={onClose} disabled={busy}>Cancel</Button>
            <Button type="submit" variant="primary" busy={busy} disabled={!content.trim()}>
              Add source
            </Button>
          </div>
        </div>
      </form>
    </div>
  )
}
