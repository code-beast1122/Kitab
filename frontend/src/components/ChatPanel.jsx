import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { Button, Empty, ErrorNote, Icon, Spinner } from './ui.jsx'
import { useConfirm } from './confirm.jsx'

/*
  Grounded chat.

  The answer streams in token by token. Citations the model writes as [1] or
  [2] are turned into clickable chips that open the exact passage they came
  from -- that is what lets you check an answer instead of trusting it.
*/
export default function ChatPanel({ notebookId, sources, activeIds, selectedCount, onCite, onSettings, onSaveNote }) {
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [needsSetup, setNeedsSetup] = useState(false)
  const [confirm, confirmDialog] = useConfirm()
  const abortRef = useRef(null)
  const endRef = useRef(null)

  // pick up the saved conversation for this notebook
  useEffect(() => {
    let alive = true
    api.listMessages(notebookId)
      .then((rows) => {
        if (!alive) return
        setMessages(rows.map((r) => ({
          role: r.role,
          text: r.content,
          sources: r.sources ?? [],
          model: r.model,
        })))
      })
      .catch(() => { /* an empty chat is fine */ })
    return () => { alive = false }
  }, [notebookId])

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, busy])

  // never leave a request running behind us
  useEffect(() => () => abortRef.current?.(), [])

  const ready = sources.length > 0 && selectedCount > 0

  function patchLast(fn) {
    setMessages((m) => {
      const copy = [...m]
      copy[copy.length - 1] = fn(copy[copy.length - 1])
      return copy
    })
  }

  function ask(e) {
    e?.preventDefault()
    const q = question.trim()
    if (!q || busy) return

    setQuestion('')
    setError(null)
    setNeedsSetup(false)
    setBusy(true)
    // what the model has already seen in this conversation
    const history = messages
      .filter((m) => m.text)
      .map((m) => ({ role: m.role, content: m.text }))

    setMessages((m) => [...m, { role: 'user', text: q },
                             { role: 'assistant', text: '', sources: [], question: q }])

    abortRef.current = api.chatStream(notebookId, q, activeIds, history, {
      onSources: (srcs, model) => patchLast((a) => ({ ...a, sources: srcs, model })),
      onDelta: (t) => patchLast((a) => ({ ...a, text: a.text + t })),
      onError: (msg, setup) => {
        setError(msg)
        setNeedsSetup(!!setup)
        setBusy(false)
        // drop the empty answer, put the question back so it is not lost
        setMessages((m) => m.slice(0, -2))
        setQuestion(q)
      },
      onDone: () => { setBusy(false); abortRef.current = null },
    })
  }

  async function clearChat() {
    const ok = await confirm({
      title: 'Clear this conversation?',
      body: 'Every message here is deleted. Notes you saved are not affected.',
      confirmLabel: 'Clear',
    })
    if (!ok) return
    try { await api.clearMessages(notebookId); setMessages([]) }
    catch (e) { setError(e.message) }
  }

  function stop() {
    abortRef.current?.()
    abortRef.current = null
    setBusy(false)
  }

  return (
    <>
      {confirmDialog}
      {messages.length > 0 && (
        <div className="flex justify-end border-b border-line px-6 py-1.5">
          <button onClick={clearChat}
                  className="text-[11px] text-muted hover:text-danger">
            Clear chat
          </button>
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-2xl px-6 py-6">
          {!messages.length && (
            <Empty
              icon={<Icon.Search />}
              title={ready ? 'Ask your sources something' : 'Add a source first'}
              hint={ready
                ? 'Answers come only from the sources you selected, with citations you can click to check.'
                : 'Use the + on the left to add a PDF, then ask away.'}
            />
          )}

          {messages.map((m, i) =>
            m.role === 'user'
              ? <UserBubble key={i} text={m.text} />
              : <Answer key={i} msg={m} onCite={onCite} onSaveNote={onSaveNote}
                        streaming={busy && i === messages.length - 1} />
          )}
          <div ref={endRef} />
        </div>
      </div>

      {error && (
        <div className="mx-6 mb-2 rounded-lg border border-danger/30 bg-danger/5 px-3 py-2">
          <p className="text-xs leading-relaxed text-danger">{error}</p>
          {needsSetup && (
            <button onClick={onSettings}
                    className="mt-1 text-xs font-medium text-accent hover:underline">
              Open Settings →
            </button>
          )}
        </div>
      )}

      {/* ---- question input ---- */}
      <form onSubmit={ask} className="border-t border-line bg-surface px-6 py-4">
        <div className="mx-auto flex max-w-2xl items-end gap-2">
          <textarea
            rows={1}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              // Enter sends, Shift+Enter starts a new line
              if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(e) }
            }}
            placeholder={ready ? 'Ask your sources a question...' : 'Add a source first'}
            disabled={!ready}
            className="max-h-40 flex-1 resize-none rounded-xl border border-line bg-paper px-4 py-2.5
                       text-sm outline-none placeholder:text-muted/60 focus:border-accent
                       disabled:opacity-60"
          />
          {busy ? (
            <Button onClick={stop} type="button" className="h-10 rounded-xl">Stop</Button>
          ) : (
            <Button type="submit" variant="primary" disabled={!ready || !question.trim()}
                    className="h-10 w-10 rounded-xl px-0">
              <Icon.Send />
            </Button>
          )}
        </div>
        {ready && (
          <p className="mx-auto mt-2 max-w-2xl text-[11px] text-muted">
            {selectedCount} {selectedCount === 1 ? 'source' : 'sources'} included
          </p>
        )}
      </form>
    </>
  )
}

function UserBubble({ text }) {
  return (
    <div className="mb-5 flex justify-end">
      <p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-accentbg
                    px-4 py-2.5 text-sm leading-relaxed text-ink">
        {text}
      </p>
    </div>
  )
}

function Answer({ msg, onCite, onSaveNote, streaming }) {
  const [saved, setSaved] = useState(false)
  const cited = new Set()

  return (
    <div className="mb-7">
      <div className="text-sm leading-relaxed text-ink">
        <Cited text={msg.text} sources={msg.sources} onCite={onCite} seen={cited} />
        {streaming && <Caret />}
      </div>

      {/* keep this answer */}
      {!streaming && msg.text && (
        <button
          onClick={() => { onSaveNote?.(msg.question ?? '', msg.text); setSaved(true) }}
          disabled={saved}
          className="mt-2 inline-flex items-center gap-1 text-[11px] text-muted
                     hover:text-accent disabled:text-muted/60"
        >
          <Icon.Note width={12} height={12} />
          {saved ? 'Saved to notes' : 'Save to notes'}
        </button>
      )}

      {/* the passages the answer was built from */}
      {!streaming && msg.sources?.length > 0 && (
        <details className="mt-3 group">
          <summary className="cursor-pointer list-none text-[11px] text-muted hover:text-ink">
            {msg.sources.length} passages used{msg.model ? ` · ${msg.model}` : ''}
          </summary>
          <div className="mt-2 space-y-2">
            {msg.sources.map((s) => (
              <button key={s.n} onClick={() => onCite(s.source_id, s.seq)}
                      className="block w-full rounded-lg border border-line bg-surface p-2.5 text-left
                                 hover:border-accent/50">
                <div className="mb-1 flex items-center gap-2">
                  <Chip n={s.n} />
                  <span className="truncate text-[11px] font-medium text-ink">{s.source}</span>
                  {s.page != null && <span className="text-[11px] text-muted">p.{s.page}</span>}
                  <span className="ml-auto text-[11px] tabular-nums text-muted">
                    {(s.score * 100).toFixed(0)}%
                  </span>
                </div>
                <p className="line-clamp-2 text-[11px] leading-relaxed text-muted">{s.text}</p>
              </button>
            ))}
          </div>
        </details>
      )}
    </div>
  )
}

/*
  Splits the answer on citation markers and swaps them for clickable chips.

  Models are inconsistent about citation markers. Accepted shapes:
      [1]            plain, what we ask for
      (1)            fullwidth brackets
      (1+L1-L4)      gpt-oss style, with a dagger and a line range

  Anything whose number does not match a real source is left as plain text.
*/
const CITE = /([[【]\s*\d+(?:†[^\]】]*)?\s*[\]】])/g
const CITE_ONE = /^[[【]\s*(\d+)(?:†[^\]】]*)?\s*[\]】]$/

function Cited({ text, sources, onCite }) {
  if (!text) return null
  const parts = text.split(CITE)

  return parts.map((part, i) => {
    const m = part.match(CITE_ONE)
    if (!m) return <span key={i} className="whitespace-pre-wrap">{part}</span>

    const n = Number(m[1])
    const src = sources?.find((s) => s.n === n)
    if (!src) return <span key={i}>{part}</span>

    return (
      <button key={i} onClick={() => onCite(src.source_id, src.seq)}
              title={`${src.source}${src.page != null ? `, p.${src.page}` : ''}`}
              className="mx-0.5 inline-flex align-baseline">
        <Chip n={n} interactive />
      </button>
    )
  })
}

function Chip({ n, interactive }) {
  return (
    <span className={`inline-flex h-4 min-w-4 items-center justify-center rounded px-1
                      text-[10px] font-semibold text-paper bg-accent
                      ${interactive ? 'hover:opacity-80' : ''}`}>
      {n}
    </span>
  )
}

function Caret() {
  return <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-accent align-text-bottom" />
}
