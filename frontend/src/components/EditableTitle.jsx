import { useEffect, useRef, useState } from 'react'

/*
  A title you can rename in place -- by double-clicking it, or from a button
  the parent owns (pass `editing` / `onEditingChange`).

  Enter or clicking away saves. Escape puts the old name back. A blank input
  counts as "changed my mind", not as deleting the name.
*/
export default function EditableTitle({
  value, onSave, editing, onEditingChange, className = '', inputClassName = '',
}) {
  const [draft, setDraft] = useState(value)
  const inputRef = useRef(null)

  // follow the name if it changes elsewhere
  useEffect(() => { setDraft(value) }, [value])

  useEffect(() => {
    if (editing) {
      inputRef.current?.focus()
      inputRef.current?.select()
    }
  }, [editing])

  function commit() {
    onEditingChange(false)
    const next = draft.trim()
    if (next && next !== value) onSave(next)
    else setDraft(value)
  }

  if (editing) {
    return (
      <input
        ref={inputRef}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={commit}
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => {
          e.stopPropagation()
          if (e.key === 'Enter') { e.preventDefault(); commit() }
          if (e.key === 'Escape') { setDraft(value); onEditingChange(false) }
        }}
        className={`min-w-0 rounded border border-accent bg-paper px-1.5 py-0.5
                    outline-none ${inputClassName || className}`}
      />
    )
  }

  return (
    <span
      onDoubleClick={(e) => { e.stopPropagation(); onEditingChange(true) }}
      title="Double-click to rename"
      className={`cursor-text truncate ${className}`}
    >
      {value}
    </span>
  )
}
