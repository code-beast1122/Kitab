import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { Icon, Spinner } from './ui.jsx'

/*
  Click a citation -> the full source text with that chunk highlighted.
  This is what makes the chat feel grounded: you can see for yourself
  where an answer came from.
*/
export default function SourceViewer({ sourceId, highlightSeq, title, onClose }) {
  const [chunks, setChunks] = useState(null)
  const hitRef = useRef(null)

  useEffect(() => { api.sourceChunks(sourceId).then(setChunks) }, [sourceId])

  // scroll to the highlighted chunk automatically
  useEffect(() => {
    if (chunks && hitRef.current) hitRef.current.scrollIntoView({ block: 'center' })
  }, [chunks])

  // close on Escape
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-6"
         onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}
           className="flex h-full max-h-[80vh] w-full max-w-2xl flex-col overflow-hidden
                      rounded-2xl border border-line bg-surface shadow-xl">
        <div className="flex items-center gap-2 border-b border-line px-4 py-3">
          <Icon.File className="text-muted" />
          <p className="truncate text-sm font-medium text-ink">{title || 'Source'}</p>
          <button onClick={onClose}
                  className="ml-auto rounded p-1 text-muted hover:bg-raised hover:text-ink">
            <Icon.X />
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          {!chunks && <div className="flex justify-center py-8 text-muted"><Spinner /></div>}

          {chunks?.map((c) => {
            const hit = c.seq === highlightSeq
            return (
              <p
                key={c.id}
                ref={hit ? hitRef : null}
                className={`mb-3 rounded-lg px-3 py-2 text-sm leading-relaxed transition-colors
                            ${hit ? 'bg-accentbg text-ink ring-1 ring-accent/40' : 'text-muted'}`}
              >
                {c.page != null && (
                  <span className="mr-2 select-none text-[11px] text-muted/70">p.{c.page}</span>
                )}
                {c.text}
              </p>
            )
          })}
        </div>
      </div>
    </div>
  )
}
