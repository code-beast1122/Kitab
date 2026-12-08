import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { Button, Empty, ErrorNote, Icon, Spinner } from './ui.jsx'
import { useConfirm } from './confirm.jsx'
import EditableTitle from './EditableTitle.jsx'

export default function NotebookList({ onOpen, onSettings }) {
  const [notebooks, setNotebooks] = useState(null)   // null = still loading
  const [error, setError] = useState(null)
  const [creating, setCreating] = useState(false)
  const [loadingSample, setLoadingSample] = useState(false)
  const [importing, setImporting] = useState(false)
  const [title, setTitle] = useState('')
  const [confirm, confirmDialog] = useConfirm()
  const [renamingId, setRenamingId] = useState(null)
  const importInputRef = useRef(null)

  const load = () => api.listNotebooks().then(setNotebooks).catch(setError)
  useEffect(() => { load() }, [])

  async function create(e) {
    e.preventDefault()
    if (!title.trim()) return
    setCreating(true)
    try {
      const nb = await api.createNotebook(title.trim())
      setTitle('')
      await load()
      onOpen(nb.id)          // open it as soon as it is created
    } catch (err) { setError(err.message) }
    finally { setCreating(false) }
  }

  async function loadSample() {
    setLoadingSample(true)
    setError(null)
    try {
      const nb = await api.loadSampleNotebook()
      await load()
      onOpen(nb.id)
    } catch (err) { setError(err.message) }
    finally { setLoadingSample(false) }
  }

  async function handleImportFile(e) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setImporting(true)
    setError(null)
    try {
      const nb = await api.importNotebook(file)
      await load()
      onOpen(nb.id)
    } catch (err) { setError(err.message) }
    finally { setImporting(false) }
  }

  async function remove(e, nb) {
    e.stopPropagation()
    const ok = await confirm({
      title: `Delete "${nb.title}"?`,
      body: 'Its sources, chat history and notes are removed with it. This cannot be undone.',
    })
    if (!ok) return
    try { await api.deleteNotebook(nb.id); load() }
    catch (err) { setError(err.message) }
  }

  return (
    <div className="mx-auto flex h-full max-w-3xl flex-col px-6">
      {confirmDialog}
      {/* ---- header ---- */}
      <header className="pt-14 pb-8">
        <div className="flex items-center gap-2 text-accent">
          <Icon.Book width={22} height={22} />
          <h1 className="font-serif text-3xl tracking-tight text-ink">Kitab</h1>
          <button onClick={onSettings} title="Settings"
                  className="ml-auto rounded-lg p-2 text-muted hover:bg-raised hover:text-ink">
            <Icon.Gear />
          </button>
        </div>
        <p className="mt-2 text-sm text-muted">
          Ask your own files anything -- everything stays on your machine.
        </p>
      </header>

      {/* ---- new notebook ---- */}
      <form onSubmit={create} className="flex gap-2">
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Name your new notebook..."
          className="flex-1 rounded-lg border border-line bg-surface px-3 py-2 text-sm
                     outline-none placeholder:text-muted/60 focus:border-accent"
        />
        <Button type="submit" variant="primary" busy={creating} disabled={!title.trim()}>
          <Icon.Plus /> Create
        </Button>
        <Button type="button" onClick={loadSample} busy={loadingSample}>
          Load sample notebook
        </Button>
        <input
          ref={importInputRef}
          type="file"
          accept=".kitab,.zip"
          onChange={handleImportFile}
          className="hidden"
        />
        <Button type="button" onClick={() => importInputRef.current?.click()} busy={importing}>
          <Icon.Upload width={15} height={15} /> Import
        </Button>
      </form>

      <ErrorNote error={error} onDismiss={() => setError(null)} />

      {/* ---- list ---- */}
      <div className="mt-6 flex-1 overflow-y-auto pb-10">
        {notebooks === null && (
          <div className="flex justify-center py-10 text-muted"><Spinner /></div>
        )}

        {notebooks?.length === 0 && (
          <Empty
            icon={<Icon.Book />}
            title="No notebooks yet"
            hint="Name one above to get started, then add your PDFs to it."
          />
        )}

        <div className="grid gap-3 sm:grid-cols-2">
          {/* a div, not a button: the rename input lives inside the card, and
              an <input> nested in a <button> is invalid HTML */}
          {notebooks?.map((nb) => (
            <div
              key={nb.id}
              role="button"
              tabIndex={0}
              onClick={() => renamingId !== nb.id && onOpen(nb.id)}
              onKeyDown={(e) => {
                if (renamingId === nb.id) return
                if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen(nb.id) }
              }}
              className="group relative cursor-pointer overflow-hidden rounded-xl border
                         border-line bg-surface p-4 text-left transition-shadow
                         hover:shadow-sm focus-visible:outline-2 focus-visible:outline-accent"
            >
              {/* book spine */}
              <span className="absolute inset-y-0 left-0 w-1 bg-accent/70" />
              <div className="flex items-start gap-2 pl-2">
                <div className="min-w-0 flex-1">
                  <EditableTitle
                    value={nb.title}
                    editing={renamingId === nb.id}
                    onEditingChange={(on) => setRenamingId(on ? nb.id : null)}
                    onSave={async (title) => { await api.renameNotebook(nb.id, title); load() }}
                    className="block truncate font-serif text-lg text-ink"
                    inputClassName="w-full font-serif text-lg text-ink"
                  />
                  <p className="mt-1 text-xs text-muted">
                    {nb.source_count} {nb.source_count === 1 ? 'source' : 'sources'}
                    {' · '}
                    {new Date(nb.created_at).toLocaleDateString()}
                  </p>
                </div>
                <span className="flex shrink-0 gap-0.5">
                  <span
                    role="button"
                    tabIndex={-1}
                    title="Rename"
                    onClick={(e) => { e.stopPropagation(); setRenamingId(nb.id) }}
                    className="rounded p-1 text-muted/0 transition-colors
                               group-hover:text-muted hover:!text-accent"
                  >
                    <Icon.Edit width={15} height={15} />
                  </span>
                  <span
                    role="button"
                    tabIndex={-1}
                    title="Delete"
                    onClick={(e) => remove(e, nb)}
                    className="rounded p-1 text-muted/0 transition-colors
                               group-hover:text-muted hover:!text-danger"
                  >
                    <Icon.Trash width={15} height={15} />
                  </span>
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
