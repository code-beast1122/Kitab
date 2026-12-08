import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import { Icon, Spinner } from './ui.jsx'
import SourcePanel from './SourcePanel.jsx'
import ChatPanel from './ChatPanel.jsx'
import StudioPanel from './StudioPanel.jsx'
import SourceViewer from './SourceViewer.jsx'
import EditableTitle from './EditableTitle.jsx'
import SearchDialog from './SearchDialog.jsx'

/* The three-column notebook screen. */
export default function NotebookView({ id, onBack, onSettings }) {
  const [notebook, setNotebook] = useState(null)
  const [sources, setSources] = useState([])
  const [selected, setSelected] = useState(new Set())   // which sources are included in chat
  const [pendingNote, setPendingNote] = useState(null)  // answer handed over by chat
  const [renaming, setRenaming] = useState(false)
  const [searching, setSearching] = useState(false)
  const [viewer, setViewer] = useState(null)            // { sourceId, seq } -- set by a citation click
  const [studioOpen, setStudioOpen] = useState(false)   // responsive drawer below lg width
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState(null)

  const loadSources = useCallback(async () => {
    const list = await api.listSources(id)
    setSources(list)
    // a newly added source gets selected automatically
    setSelected((prev) => new Set([...prev, ...list.map((s) => s.id)].filter(
      (sid) => list.some((s) => s.id === sid))))
    return list
  }, [id])

  useEffect(() => {
    api.getNotebook(id).then(setNotebook)
    loadSources()
  }, [id, loadSources])

  /*
    While a source is being read, poll for its progress. The poll stops as
    soon as everything is ready or failed, so an idle notebook makes no
    requests at all.
  */
  useEffect(() => {
    if (!sources.some((s) => s.status === 'processing')) return
    const timer = setInterval(loadSources, 900)
    return () => clearInterval(timer)
  }, [sources, loadSources])

  // Ctrl+K opens search, the way every editor does it
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'k' && (e.ctrlKey || e.metaKey)) {
        e.preventDefault()
        setSearching(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const toggle = (sid) => setSelected((prev) => {
    const next = new Set(prev)
    next.has(sid) ? next.delete(sid) : next.add(sid)
    return next
  })

  if (!notebook) {
    return <div className="flex h-full items-center justify-center text-muted"><Spinner /></div>
  }

  // everything selected = no filter needs to be sent
  const activeIds = selected.size === sources.length ? null : [...selected]

  return (
    <div className="flex h-full flex-col">
      {/* ---- top bar ---- */}
      <header className="group/head flex items-center gap-2 border-b border-line bg-surface px-4 py-2.5">
        <button onClick={onBack} className="rounded-lg p-1.5 text-muted hover:bg-raised hover:text-ink">
          <Icon.Back />
        </button>
        <Icon.Book width={16} height={16} className="text-accent" />
        <EditableTitle
          value={notebook.title}
          editing={renaming}
          onEditingChange={setRenaming}
          onSave={async (title) => setNotebook(await api.renameNotebook(id, title))}
          className="font-serif text-lg text-ink"
        />
        <button onClick={() => setRenaming(true)} title="Rename notebook"
                className="rounded p-1 text-muted/0 hover:bg-raised hover:text-ink
                           group-hover/head:text-muted">
          <Icon.Edit width={14} height={14} />
        </button>
        <button onClick={() => setSearching(true)} title="Search sources (Ctrl+K)"
                className="ml-auto rounded-lg p-1.5 text-muted hover:bg-raised hover:text-ink">
          <Icon.Search width={15} height={15} />
        </button>
        <button
          onClick={async () => {
            setExporting(true)
            setExportError(null)
            try {
              await api.exportNotebook(id, notebook.title)
            } catch (err) {
              setExportError(err.message)
            } finally {
              setExporting(false)
            }
          }}
          disabled={exporting}
          title="Export notebook (.kitab)"
          className="flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-xs font-medium
                     text-muted hover:bg-raised hover:text-ink disabled:opacity-50"
        >
          {exporting ? <Spinner /> : <Icon.Download width={15} height={15} />}
          <span className="hidden sm:inline">Export</span>
        </button>
        <button
          onClick={() => setStudioOpen((v) => !v)}
          title="Toggle Studio"
          className={`flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-xs font-medium lg:hidden ${
            studioOpen ? 'bg-raised text-ink' : 'text-muted hover:bg-raised hover:text-ink'
          }`}
        >
          <Icon.Note width={15} height={15} />
          <span>Studio</span>
        </button>
        <button onClick={onSettings} title="Settings"
                className="rounded-lg p-1.5 text-muted hover:bg-raised hover:text-ink">
          <Icon.Gear />
        </button>
      </header>

      {exportError && (
        <div className="flex items-center justify-between border-b border-danger/30 bg-danger/5 px-4 py-1.5 text-xs text-danger">
          <span>Export failed: {exportError}</span>
          <button onClick={() => setExportError(null)} className="text-danger/70 hover:text-danger">
            <Icon.X width={14} height={14} />
          </button>
        </div>
      )}

      {/* ---- three columns ---- */}
      <div className="relative flex min-h-0 flex-1">
        <aside className="flex w-72 shrink-0 flex-col border-r border-line bg-surface">
          <SourcePanel
            notebookId={id}
            sources={sources}
            selected={selected}
            onToggle={toggle}
            onChanged={loadSources}
            onOpenSource={(sid) => setViewer({ sourceId: sid, seq: null })}
          />
        </aside>

        <main className="flex min-w-0 flex-1 flex-col">
          <ChatPanel
            notebookId={id}
            sources={sources}
            activeIds={activeIds}
            selectedCount={selected.size}
            onCite={(sourceId, seq) => setViewer({ sourceId, seq })}
            onSettings={onSettings}
            onSaveNote={(title, content) => setPendingNote({ title, content })}
          />
        </main>

        {studioOpen && (
          <div
            onClick={() => setStudioOpen(false)}
            className="fixed inset-0 z-30 bg-black/25 lg:hidden"
          />
        )}

        <aside
          className={`${
            studioOpen
              ? 'fixed inset-y-0 right-0 z-40 flex w-80 max-w-full shadow-xl'
              : 'hidden'
          } shrink-0 flex-col border-l border-line bg-surface lg:static lg:z-auto lg:flex lg:w-80 lg:shadow-none`}
        >
          <div className="flex items-center justify-between border-b border-line px-4 py-2 lg:hidden">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted">Studio</span>
            <button
              onClick={() => setStudioOpen(false)}
              title="Close Studio"
              className="rounded p-1 text-muted hover:bg-raised hover:text-ink"
            >
              <Icon.X width={14} height={14} />
            </button>
          </div>
          <StudioPanel
            notebookId={id}
            pendingNote={pendingNote}
            onPendingHandled={() => setPendingNote(null)}
            onSettings={onSettings}
          />
        </aside>
      </div>

      {searching && (
        <SearchDialog
          notebookId={id}
          onOpenChunk={(sourceId, seq) => setViewer({ sourceId, seq })}
          onClose={() => setSearching(false)}
        />
      )}

      {viewer && (
        <SourceViewer
          sourceId={viewer.sourceId}
          highlightSeq={viewer.seq}
          title={sources.find((s) => s.id === viewer.sourceId)?.title}
          onClose={() => setViewer(null)}
        />
      )}
    </div>
  )
}
