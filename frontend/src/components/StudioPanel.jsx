import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import { Button, ErrorNote, Icon, PanelHeader, Spinner } from './ui.jsx'
import NoteEditor from './NoteEditor.jsx'
import { useConfirm } from './confirm.jsx'
import StudyViewer from './StudyViewer.jsx'
import AudioPlayer, { HOSTS_BY_LANG, TranscriptView } from './AudioPlayer.jsx'

/*
  Studio -- notes now, Audio Overviews later.
*/
const AIDS = [
  { kind: 'summary',    label: 'Summary',    icon: Icon.Doc },
  { kind: 'flashcards', label: 'Flashcards', icon: Icon.Note },
  { kind: 'quiz',       label: 'Quiz',       icon: Icon.Search },
]

export default function StudioPanel({ notebookId, pendingNote, onPendingHandled, onSettings }) {
  const [notes, setNotes] = useState(null)
  const [open, setOpen] = useState(null)      // the note being edited
  const [error, setError] = useState(null)
  const [confirm, confirmDialog] = useConfirm()
  const [aids, setAids] = useState([])
  const [openAid, setOpenAid] = useState(null)
  const [generating, setGenerating] = useState(null)   // which kind is running
  const [needsSetup, setNeedsSetup] = useState(false)
  const [audio, setAudio] = useState([])
  const [audioLang, setAudioLang] = useState('en')
  const [transcript, setTranscript] = useState(null)
  const [makingAudio, setMakingAudio] = useState(false)

  const load = useCallback(
    () => api.listNotes(notebookId).then(setNotes).catch((e) => setError(e.message)),
    [notebookId],
  )
  const loadAids = useCallback(
    () => api.listAids(notebookId).then(setAids).catch(() => {}),
    [notebookId],
  )

  const loadAudio = useCallback(
    () => api.listAudio(notebookId).then(setAudio).catch(() => {}),
    [notebookId],
  )

  useEffect(() => { load(); loadAids(); loadAudio() }, [load, loadAids, loadAudio])

  // an overview takes a while -- poll only while one is being made
  const working = audio.some((a) => a.status !== 'done' && a.status !== 'failed')
  useEffect(() => {
    if (!working) return
    const t = setInterval(loadAudio, 1500)
    return () => clearInterval(t)
  }, [working, loadAudio])

  async function makeAudio() {
    setMakingAudio(true)
    setError(null)
    setNeedsSetup(false)
    try {
      await api.createAudio(notebookId, null, audioLang)
      await loadAudio()
    } catch (e) {
      setError(e.message)
      setNeedsSetup(/provider|settings|configur/i.test(e.message))
    } finally {
      setMakingAudio(false)
    }
  }

  async function removeAudio(a) {
    const ok = await confirm({
      title: 'Delete this audio overview?',
      body: 'The audio file is removed from your computer.',
    })
    if (!ok) return
    try { await api.deleteAudio(a.id); await loadAudio() }
    catch (e) { setError(e.message) }
  }

  async function generate(kind) {
    setGenerating(kind)
    setError(null)
    setNeedsSetup(false)
    try {
      const aid = await api.generateAid(notebookId, kind)
      await loadAids()
      setOpenAid(aid)
    } catch (e) {
      setError(e.message)
      // "no provider configured" comes back as a 409
      setNeedsSetup(/provider|settings|configur/i.test(e.message))
    } finally {
      setGenerating(null)
    }
  }

  async function removeAid() {
    const ok = await confirm({
      title: `Delete this ${openAid.kind}?`,
      body: 'You can always generate a new one.',
    })
    if (!ok) return
    try { await api.deleteAid(openAid.id); setOpenAid(null); await loadAids() }
    catch (e) { setError(e.message) }
  }

  const create = useCallback(async (title = '', content = '') => {
    try {
      const note = await api.createNote(notebookId, title, content)
      await load()
      return note
    } catch (e) { setError(e.message); return null }
  }, [notebookId, load])

  // chat can hand an answer over to be saved as a note
  useEffect(() => {
    if (!pendingNote) return
    create(pendingNote.title, pendingNote.content).then(() => onPendingHandled?.())
  }, [pendingNote, create, onPendingHandled])

  async function save(title, content) {
    try {
      await api.updateNote(open.id, title, content)
      setOpen((n) => ({ ...n, title, content }))
      await load()
    } catch (e) { setError(e.message) }
  }

  async function remove() {
    const ok = await confirm({
      title: 'Delete this note?',
      body: 'This cannot be undone.',
    })
    if (!ok) return
    try { await api.deleteNote(open.id); setOpen(null); await load() }
    catch (e) { setError(e.message) }
  }

  return (
    <>
      {confirmDialog}
      <PanelHeader
        icon={<Icon.Note />}
        title="Notes"
        count={notes?.length}
        action={
          <Button variant="ghost" className="px-2 py-1" title="New note"
                  onClick={async () => { const n = await create(); if (n) setOpen(n) }}>
            <Icon.Plus width={15} height={15} />
          </Button>
        }
      />

      <ErrorNote error={error} onDismiss={() => setError(null)} />

      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3">
        {notes === null && (
          <div className="flex justify-center py-6 text-muted"><Spinner /></div>
        )}

        {notes?.length === 0 && (
          <p className="px-1 py-4 text-center text-xs leading-relaxed text-muted">
            No notes yet. Press + to write one, or save an answer from the chat.
          </p>
        )}

        {notes?.map((n) => (
          <button
            key={n.id}
            onClick={() => setOpen(n)}
            className="block w-full rounded-xl border border-line bg-paper p-3 text-left
                       transition-colors hover:border-accent/50"
          >
            <p className="truncate text-sm font-medium text-ink">{n.title}</p>
            {n.content && (
              <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-muted">
                {n.content}
              </p>
            )}
            <p className="mt-1.5 text-[10px] text-muted/70">
              {new Date(n.updated_at).toLocaleDateString()}
            </p>
          </button>
        ))}

        {/* ---- audio overview ---- */}
        <div className="mt-5 border-t border-line pt-4">
          <div className="mb-2 flex items-center gap-1.5">
            <p className="text-xs font-semibold uppercase tracking-wider text-muted">
              Audio Overview
            </p>
            <select
              value={audioLang}
              onChange={(e) => setAudioLang(e.target.value)}
              disabled={makingAudio || working}
              aria-label="Audio Overview language"
              className="ml-auto rounded-md border border-line bg-paper px-1.5 py-0.5 text-[11px]
                         text-ink focus:border-accent focus:outline-none disabled:opacity-50"
            >
              <option value="en">English</option>
              <option value="ur">اردو (Urdu)</option>
              <option value="hi">हिन्दी (Hindi)</option>
            </select>
            <Button variant="ghost" className="px-2 py-0.5"
                    onClick={makeAudio} busy={makingAudio} disabled={working}
                    title="Turn your sources into a two-host podcast">
              <Icon.Plus width={14} height={14} />
            </Button>
          </div>
          {(audioLang === 'ur' || audioLang === 'hi') && (
            <p className="mb-2 px-0.5 text-[10px] leading-snug text-muted">
              Uses online voices (internet required).
            </p>
          )}

          {!audio.length && !working && (
            <p className="px-1 pb-2 text-[11px] leading-relaxed text-muted">
              Two hosts discuss your sources. Takes a minute or two.
            </p>
          )}

          <div className="space-y-2">
            {audio.map((a) =>
              a.status === 'done'
                ? <AudioPlayer key={a.id} audio={a}
                    onOpenTranscript={() => api.getAudio(a.id).then(setTranscript)}
                    onDelete={() => removeAudio(a)} />
                : <AudioProgress key={a.id} audio={a} onDelete={() => removeAudio(a)} />
            )}
          </div>
        </div>

        {/* ---- study aids ---- */}
        <div className="mt-5 border-t border-line pt-4">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted">
            Study aids
          </p>

          <div className="grid grid-cols-3 gap-1.5">
            {AIDS.map(({ kind, label, icon: AidIcon }) => (
              <button
                key={kind}
                onClick={() => generate(kind)}
                disabled={generating !== null}
                title={`Generate ${label.toLowerCase()} from your sources`}
                className="flex flex-col items-center gap-1 rounded-lg border border-line
                           bg-paper px-2 py-2.5 text-[11px] text-muted transition-colors
                           hover:border-accent/50 hover:text-ink disabled:opacity-50"
              >
                {generating === kind
                  ? <Spinner />
                  : <AidIcon width={15} height={15} />}
                {label}
              </button>
            ))}
          </div>

          {generating && (
            <p className="mt-2 text-center text-[11px] text-muted">
              Reading your sources...
            </p>
          )}

          {needsSetup && (
            <button onClick={onSettings}
                    className="mt-2 block w-full text-center text-[11px] font-medium
                               text-accent hover:underline">
              Open Settings &rarr;
            </button>
          )}

          <div className="mt-2 space-y-1.5">
            {aids.map((a) => (
              <button
                key={a.id}
                onClick={() => setOpenAid(a)}
                className="flex w-full items-center gap-2 rounded-lg border border-line
                           bg-paper px-2.5 py-2 text-left hover:border-accent/50"
              >
                <span className="truncate text-xs text-ink">{a.title}</span>
                <span className="ml-auto shrink-0 text-[10px] text-muted">
                  {a.format === 'json' ? `${a.content.length} items` : 'text'}
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>

      {transcript && (
        <TranscriptView
          script={transcript.script}
          title={transcript.title}
          language={transcript.language}
          onClose={() => setTranscript(null)}
          onSaveNote={async () => {
            const names = HOSTS_BY_LANG[transcript.language] ?? HOSTS_BY_LANG.en
            const text = (transcript.script || [])
              .map((t) => `${names[t.speaker] ?? t.speaker}: ${t.line}`).join('\n\n')
            await api.createNote(notebookId, transcript.title, text)
            setTranscript(null)
            await load()
          }}
        />
      )}

      {openAid && (
        <StudyViewer aid={openAid} onDelete={removeAid} onClose={() => setOpenAid(null)} />
      )}

      {open && (
        <NoteEditor
          key={open.id}
          note={open}
          onSave={save}
          onDelete={remove}
          onClose={() => setOpen(null)}
        />
      )}
    </>
  )
}

const AUDIO_STAGE = {
  writing: 'Writing the script...',
  downloading_voices: 'Downloading voices (one time, ~120 MB)...',
  speaking: 'Recording',
  assembling: 'Putting it together...',
}

/* An overview that is still being made, or one that failed. */
function AudioProgress({ audio, onDelete }) {
  const p = audio.progress || {}

  if (audio.status === 'failed') {
    return (
      <div className="rounded-xl border border-danger/30 bg-danger/5 p-3">
        <div className="flex items-start gap-2">
          <p className="flex-1 text-[11px] leading-relaxed text-danger">
            {p.error || 'Could not make the audio'}
          </p>
          <button onClick={onDelete} className="shrink-0 text-danger/60 hover:text-danger">
            <Icon.X width={12} height={12} />
          </button>
        </div>
      </div>
    )
  }

  const pct = p.total ? Math.round((p.done / p.total) * 100) : null

  return (
    <div className="rounded-xl border border-line bg-paper p-3">
      <div className="flex items-center gap-2">
        <span className="text-accent"><Spinner /></span>
        <p className="flex-1 text-[11px] text-muted">
          {AUDIO_STAGE[p.stage] ?? 'Starting...'}
          {pct !== null && ` ${p.done}/${p.total}`}
        </p>
        <button onClick={onDelete} title="Cancel"
                className="shrink-0 text-muted/60 hover:text-danger">
          <Icon.X width={12} height={12} />
        </button>
      </div>
      {pct !== null && (
        <div className="mt-2 h-1 overflow-hidden rounded-full bg-line">
          <div className="h-full rounded-full bg-accent transition-all duration-300"
               style={{ width: `${pct}%` }} />
        </div>
      )}
    </div>
  )
}
