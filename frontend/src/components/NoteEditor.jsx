import { useEffect, useRef, useState } from 'react'
import { Button, Icon } from './ui.jsx'

/*
  A note open for editing.

  Saving happens on Ctrl+S, on Save, and on close -- so text is never lost
  by clicking away, which is the usual way notes disappear.
*/
export default function NoteEditor({ note, onSave, onDelete, onClose }) {
  const [title, setTitle] = useState(note.title ?? '')
  const [content, setContent] = useState(note.content ?? '')
  const [saving, setSaving] = useState(false)
  const bodyRef = useRef(null)

  const dirty = title !== (note.title ?? '') || content !== (note.content ?? '')

  // a brand new note opens with the cursor already in the body
  useEffect(() => { bodyRef.current?.focus() }, [])

  async function save({ close } = {}) {
    if (dirty) {
      setSaving(true)
      try { await onSave(title, content) }
      finally { setSaving(false) }
    }
    if (close) onClose()
  }

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') save({ close: true })
      if (e.key === 's' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); save() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-6"
         onClick={() => save({ close: true })}>
      <div onClick={(e) => e.stopPropagation()}
           className="flex h-full max-h-[80vh] w-full max-w-2xl flex-col overflow-hidden
                      rounded-2xl border border-line bg-surface shadow-xl">

        <div className="flex items-center gap-2 border-b border-line px-4 py-3">
          <Icon.Note className="shrink-0 text-muted" />
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Untitled note"
            className="min-w-0 flex-1 bg-transparent font-serif text-lg text-ink outline-none
                       placeholder:text-muted/50"
          />
          <button onClick={() => save({ close: true })}
                  className="rounded p-1 text-muted hover:bg-raised hover:text-ink">
            <Icon.X />
          </button>
        </div>

        <textarea
          ref={bodyRef}
          value={content}
          onChange={(e) => setContent(e.target.value)}
          placeholder="Write anything..."
          className="min-h-0 flex-1 resize-none bg-transparent px-6 py-5 text-sm leading-relaxed
                     text-ink outline-none placeholder:text-muted/50"
        />

        <div className="flex items-center gap-2 border-t border-line px-4 py-3">
          <Button variant="danger" onClick={onDelete}>
            <Icon.Trash width={14} height={14} /> Delete
          </Button>
          <span className="ml-auto text-[11px] text-muted">
            {saving ? 'Saving...' : dirty ? 'Unsaved changes' : 'Saved'}
          </span>
          <Button variant="primary" onClick={() => save({ close: true })} disabled={!dirty && !saving}>
            Save
          </Button>
        </div>
      </div>
    </div>
  )
}
