import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { Icon, Spinner } from './ui.jsx'

const MODES = [
  { id: 'hybrid',   label: 'Best',    hint: 'Meaning and exact text together' },
  { id: 'semantic', label: 'Meaning', hint: 'Finds related ideas, not exact words' },
  { id: 'keyword',  label: 'Exact',   hint: 'Literal matches only' },
]

/*
  Search across every source in the notebook.

  FTS5 marks the matched words with [[ ]] in its snippet; we split on those
  and highlight them, so you can see why a result came back.
*/
export default function SearchDialog({ notebookId, onOpenChunk, onClose }) {
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState('hybrid')
  const [results, setResults] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const inputRef = useRef(null)

  useEffect(() => { inputRef.current?.focus() }, [])

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  // search as you type, but wait for a pause
  useEffect(() => {
    const q = query.trim()
    if (!q) { setResults(null); setError(null); return }

    const timer = setTimeout(async () => {
      setBusy(true)
      setError(null)
      try {
        setResults(await api.search(notebookId, q, null, mode, 20))
      } catch (e) {
        setError(e.message)
        setResults([])
      } finally {
        setBusy(false)
      }
    }, 250)

    return () => clearTimeout(timer)
  }, [query, mode, notebookId])

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/40 p-6 pt-20"
         onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}
           className="flex max-h-[70vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl
                      border border-line bg-surface shadow-xl">

        <div className="flex items-center gap-2 border-b border-line px-4 py-3">
          <Icon.Search className="shrink-0 text-muted" />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search your sources..."
            className="min-w-0 flex-1 bg-transparent text-sm text-ink outline-none
                       placeholder:text-muted/60"
          />
          {busy && <Spinner />}
          <button onClick={onClose}
                  className="rounded p-1 text-muted hover:bg-raised hover:text-ink">
            <Icon.X />
          </button>
        </div>

        <div className="flex items-center gap-1 border-b border-line px-4 py-2">
          {MODES.map((m) => (
            <button
              key={m.id}
              onClick={() => setMode(m.id)}
              title={m.hint}
              className={`rounded-full px-2.5 py-1 text-[11px] transition-colors
                          ${mode === m.id ? 'bg-accent text-paper'
                                          : 'text-muted hover:bg-raised hover:text-ink'}`}
            >
              {m.label}
            </button>
          ))}
          {results && (
            <span className="ml-auto text-[11px] text-muted">
              {results.length} {results.length === 1 ? 'result' : 'results'}
            </span>
          )}
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto p-2">
          {error && (
            <p className="px-3 py-4 text-center text-xs text-danger">{error}</p>
          )}

          {!query.trim() && !error && (
            <p className="px-3 py-8 text-center text-xs leading-relaxed text-muted">
              Type to search across every source in this notebook.<br />
              Put "quotes around a phrase" to match it exactly.
            </p>
          )}

          {results?.length === 0 && query.trim() && !busy && !error && (
            <p className="px-3 py-8 text-center text-xs text-muted">
              Nothing found for “{query.trim()}”.
            </p>
          )}

          {results?.map((hit) => (
            <button
              key={`${hit.source_id}-${hit.seq}`}
              onClick={() => { onOpenChunk(hit.source_id, hit.seq); onClose() }}
              className="mb-1 block w-full rounded-lg px-3 py-2.5 text-left hover:bg-raised"
            >
              <div className="mb-1 flex items-center gap-2">
                <Icon.File width={12} height={12} className="shrink-0 text-muted" />
                <span className="truncate text-[11px] font-medium text-ink">{hit.source}</span>
                {hit.page != null && (
                  <span className="shrink-0 text-[11px] text-muted">p.{hit.page}</span>
                )}
                {hit.found_by?.length === 2 && (
                  <span className="shrink-0 rounded-full bg-accentbg px-1.5 text-[10px] text-accent">
                    strong
                  </span>
                )}
              </div>
              <p className="line-clamp-3 text-xs leading-relaxed text-muted">
                <Highlight text={hit.snippet || hit.text} />
              </p>
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}

/* FTS5 wraps matched words in [[ ]] -- turn those into highlights. */
function Highlight({ text }) {
  if (!text) return null
  return text.split(/(\[\[.*?\]\])/g).map((part, i) => {
    const m = part.match(/^\[\[(.*)\]\]$/)
    return m
      ? <mark key={i} className="rounded bg-accentbg px-0.5 text-ink">{m[1]}</mark>
      : <span key={i}>{part}</span>
  })
}
