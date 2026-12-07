import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { Button, Empty, ErrorNote, Icon, PanelHeader, Spinner } from './ui.jsx'
import { useConfirm } from './confirm.jsx'
import PasteDialog from './PasteDialog.jsx'

const ACCEPT = '.pdf,.docx,.txt,.md,.markdown'

// what icon and label each source type gets in the list
const KIND = {
  pdf:     { icon: Icon.File,  label: 'PDF' },
  docx:    { icon: Icon.Doc,   label: 'Word' },
  txt:     { icon: Icon.Doc,   label: 'Text' },
  text:    { icon: Icon.Paste, label: 'Pasted' },
  md:      { icon: Icon.Doc,   label: 'Markdown' },
  url:     { icon: Icon.Globe, label: 'Web page' },
  youtube: { icon: Icon.Play,  label: 'YouTube' },
}

const STAGE = {
  queued:    'Waiting...',
  fetching:  'Fetching...',
  reading:   'Reading...',
  chunking:  'Splitting into chunks...',
  embedding: 'Embedding',
  saving:    'Saving...',
}

/*
  Rough time remaining, measured from how fast this machine is actually
  going.

  A hardcoded "68ms per chunk" would be right on the laptop it was measured
  on and wrong everywhere else. Timing the first few batches instead means a
  slow machine reports an honestly slow estimate.
*/
function useEta(stage, done, total) {
  const anchor = useRef(null)

  useEffect(() => {
    if (stage !== 'embedding') anchor.current = null
    else if (!anchor.current) anchor.current = { at: Date.now(), from: done }
  }, [stage, done])

  if (stage !== 'embedding' || !anchor.current || !total) return null

  const moved = done - anchor.current.from
  const elapsed = Date.now() - anchor.current.at

  // Guessing off one batch gives a wild number that then visibly corrects
  // itself, which reads as a bug. Wait for a real sample.
  if (moved < 64 || elapsed < 3000) return null

  const secs = Math.round(((total - done) * elapsed) / moved / 1000)
  if (secs < 45) return 'less than a minute left'
  return `about ${Math.round(secs / 60)} min left`
}

/* Stage text, plus a bar once we know how many chunks there are. */
function Progress({ meta }) {
  const { stage, done = 0, total = 0 } = meta
  const pct = total ? Math.round((done / total) * 100) : null
  const eta = useEta(stage, done, total)

  return (
    <div className="mt-1">
      <p className="text-[11px] text-muted">
        {STAGE[stage] ?? 'Working...'}
        {pct !== null && ` ${done}/${total}`}
        {eta && <span className="text-muted/70"> · {eta}</span>}
      </p>
      {pct !== null && (
        <div className="mt-1 h-1 overflow-hidden rounded-full bg-line">
          <div className="h-full rounded-full bg-accent transition-all duration-300"
               style={{ width: `${pct}%` }} />
        </div>
      )}
    </div>
  )
}

export default function SourcePanel({ notebookId, sources, selected, onToggle, onChanged, onOpenSource }) {
  const fileRef = useRef(null)
  const [busy, setBusy] = useState(null)      // 'file' | 'url' | null
  const [error, setError] = useState(null)
  const [adding, setAdding] = useState(false) // is the add row open?
  const [url, setUrl] = useState('')
  const [confirm, confirmDialog] = useConfirm()
  const [pasting, setPasting] = useState(false)

  async function run(kind, fn) {
    setBusy(kind)
    setError(null)
    try {
      await fn()
      await onChanged()
      return true
    } catch (err) {
      setError(err.message)
      return false
    } finally {
      setBusy(null)
    }
  }

  async function upload(e) {
    const file = e.target.files?.[0]
    e.target.value = ''                       // so the same file can be picked again
    if (file) await run('file', () => api.uploadSource(notebookId, file))
  }

  async function addUrl(e) {
    e.preventDefault()
    const link = url.trim()
    if (!link) return
    const ok = await run('url', () => api.addUrlSource(notebookId, link))
    if (ok) { setUrl(''); setAdding(false) }
  }

  async function remove(e, src) {
    e.stopPropagation()
    const ok = await confirm({
      title: `Remove "${src.title}"?`,
      body: 'Answers that cited this source will no longer link to it.',
      confirmLabel: 'Remove',
    })
    if (!ok) return
    try { await api.deleteSource(src.id); await onChanged() }
    catch (err) { setError(err.message) }
  }

  return (
    <>
      {confirmDialog}
      {pasting && (
        <PasteDialog
          onAdd={async (title, content) => {
            await api.addTextSource(notebookId, title, content)
            await onChanged()
          }}
          onClose={() => setPasting(false)}
        />
      )}
      <PanelHeader
        icon={<Icon.File />}
        title="Sources"
        count={sources.length}
        action={
          <Button variant="ghost" onClick={() => setAdding((v) => !v)}
                  className="px-2 py-1" title="Add a source">
            <Icon.Plus width={15} height={15} />
          </Button>
        }
      />
      <input ref={fileRef} type="file" accept={ACCEPT} onChange={upload} className="hidden" />

      {/* ---- add a source ---- */}
      {adding && (
        <div className="space-y-2 border-b border-line bg-paper px-3 py-3">
          <Button variant="outline" onClick={() => fileRef.current?.click()}
                  busy={busy === 'file'} className="w-full">
            <Icon.File width={14} height={14} /> Upload a file
          </Button>
          <p className="text-center text-[10px] text-muted">PDF · Word · Text · Markdown</p>

          <div className="flex items-center gap-2 py-1">
            <span className="h-px flex-1 bg-line" />
            <span className="text-[10px] uppercase tracking-wider text-muted">or</span>
            <span className="h-px flex-1 bg-line" />
          </div>

          <Button variant="outline" onClick={() => { setPasting(true); setAdding(false) }}
                  className="w-full">
            <Icon.Paste width={14} height={14} /> Paste text
          </Button>

          <div className="flex items-center gap-2 py-1">
            <span className="h-px flex-1 bg-line" />
            <span className="text-[10px] uppercase tracking-wider text-muted">or</span>
            <span className="h-px flex-1 bg-line" />
          </div>

          <form onSubmit={addUrl} className="flex gap-1.5">
            <input
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="Paste a link..."
              className="min-w-0 flex-1 rounded-lg border border-line bg-surface px-2.5 py-1.5
                         text-xs outline-none placeholder:text-muted/60 focus:border-accent"
            />
            <Button type="submit" variant="primary" busy={busy === 'url'}
                    disabled={!url.trim()} className="px-2.5">
              <Icon.Plus width={14} height={14} />
            </Button>
          </form>
          <p className="text-center text-[10px] text-muted">Web page or YouTube video</p>
        </div>
      )}

      <ErrorNote error={error} onDismiss={() => setError(null)} />

      <div className="min-h-0 flex-1 overflow-y-auto p-2">
        {!sources.length && !busy && (
          <Empty icon={<Icon.File />} title="No sources yet"
                 hint="Press + to upload a file or paste a link." />
        )}

        {sources.map((s) => {
          const meta = JSON.parse(s.meta || '{}')
          const kind = KIND[s.type] ?? { icon: Icon.File, label: s.type }
          const KindIcon = kind.icon
          const working = s.status === 'processing'
          const failed = s.status === 'failed'
          const on = selected.has(s.id) && !working && !failed

          return (
            <div
              key={s.id}
              onClick={() => !working && !failed && onOpenSource(s.id)}
              className={`group flex items-start gap-2 rounded-lg px-2 py-2
                          ${working || failed ? '' : 'cursor-pointer hover:bg-raised'}`}
            >
              {working ? (
                <span className="mt-0.5 w-3.5 shrink-0 text-accent"><Spinner /></span>
              ) : (
                <input
                  type="checkbox"
                  checked={on}
                  disabled={failed}
                  onClick={(e) => e.stopPropagation()}
                  onChange={() => onToggle(s.id)}
                  className="mt-1 h-3.5 w-3.5 shrink-0 accent-[var(--color-accent)]
                             disabled:opacity-40"
                  title="Include in chat"
                />
              )}

              <KindIcon width={14} height={14}
                        className={`mt-0.5 shrink-0 ${failed ? 'text-danger'
                                                     : on ? 'text-accent' : 'text-muted'}`} />

              <div className="min-w-0 flex-1">
                <p className={`truncate text-sm ${on ? 'text-ink' : 'text-muted'}`}>{s.title}</p>

                {working ? <Progress meta={meta} />
                 : failed ? (
                   <p className="mt-0.5 text-[11px] leading-relaxed text-danger">
                     {meta.error || 'Could not read this source'}
                   </p>
                 ) : (
                   <>
                     {s.summary && (
                       <p className="mt-0.5 line-clamp-2 text-[11px] leading-relaxed text-muted">
                         {s.summary}
                       </p>
                     )}
                     <p className="mt-0.5 truncate text-[10px] text-muted/70">
                       {kind.label}
                       {meta.pages ? ` · ${meta.pages} pages` : ''}
                       {` · ${s.chunk_count} chunks`}
                     </p>
                   </>
                 )}
              </div>

              <span onClick={(e) => remove(e, s)}
                    className="rounded p-0.5 text-muted/0 group-hover:text-muted hover:!text-danger">
                <Icon.Trash width={14} height={14} />
              </span>
            </div>
          )
        })}
      </div>
    </>
  )
}
