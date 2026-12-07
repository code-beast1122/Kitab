import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { Button, ErrorNote, Icon, Spinner } from './ui.jsx'
import { useConfirm } from './confirm.jsx'

/*
  Settings -- bring your own key.

  Nothing here ships with Kitab. The user picks a provider, pastes their own
  key, and it is encrypted before it reaches the database. The key is never
  sent back to this page; we only ever receive a mask like "nvapi******jEob".
*/
export default function Settings({ onBack }) {
  const [state, setState] = useState(null)
  const [open, setOpen] = useState(null)      // which provider card is expanded
  const [error, setError] = useState(null)
  const [togglingOffline, setTogglingOffline] = useState(false)

  const load = () => api.getSettings().then(setState).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  async function toggleOffline() {
    setTogglingOffline(true)
    setError(null)
    try {
      setState(await api.setOffline(!state.offline_mode))
    } catch (e) {
      setError(e.message)
    } finally {
      setTogglingOffline(false)
    }
  }

  if (!state) {
    return <div className="flex h-full items-center justify-center text-muted"><Spinner /></div>
  }

  const active = state.active_provider
  const activeLabel = state.catalog.find((p) => p.id === active)?.label

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-2xl px-6 pb-16">
        <header className="flex items-center gap-3 py-6">
          <button onClick={onBack}
                  className="rounded-lg p-1.5 text-muted hover:bg-raised hover:text-ink">
            <Icon.Back />
          </button>
          <h1 className="font-serif text-2xl text-ink">Settings</h1>
        </header>

        {/* ---- offline mode toggle ---- */}
        <div className="mb-6 flex items-center justify-between gap-4 rounded-xl border border-line bg-surface px-4 py-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <p className="text-sm font-medium text-ink">Offline mode</p>
              {state.offline_mode && (
                <span className="rounded-full bg-accent px-2 py-0.5 text-[10px] font-medium text-paper">
                  local only
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-muted">
              Only allow local Ollama and local Piper TTS. Blocks all cloud providers and online voices.
            </p>
          </div>
          <Button
            type="button"
            variant={state.offline_mode ? 'primary' : 'default'}
            busy={togglingOffline}
            onClick={toggleOffline}
            aria-pressed={!!state.offline_mode}
          >
            {state.offline_mode ? 'Offline: ON' : 'Offline: OFF'}
          </Button>
        </div>

        {/* ---- what is in use right now ---- */}
        {active ? (
          <div className="mb-6 flex items-start gap-2 rounded-xl border border-accent/30 bg-accentbg px-4 py-3">
            <span className="mt-0.5 text-accent"><Icon.Check width={15} height={15} /></span>
            <div className="text-sm">
              <p className="font-medium text-ink">{activeLabel} is in use</p>
              <p className="mt-0.5 font-mono text-xs text-muted">{state.active_model}</p>
            </div>
          </div>
        ) : (
          <div className="mb-6 flex items-start gap-2 rounded-xl border border-line px-4 py-3">
            <span className="mt-0.5 text-muted"><Icon.Alert width={15} height={15} /></span>
            <div className="text-sm">
              <p className="font-medium text-ink">No provider set up yet</p>
              <p className="mt-0.5 text-xs text-muted">
                Chat stays disabled until you add a key below, or start Ollama for a
                fully offline setup.
              </p>
            </div>
          </div>
        )}

        <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted">
          Model provider
        </h2>

        <ErrorNote error={error} onDismiss={() => setError(null)} />

        <div className="space-y-2">
          {state.catalog.map((p) => (
            <ProviderCard
              key={p.id}
              preset={p}
              saved={state.configured[p.id]}
              isActive={active === p.id}
              activeModel={active === p.id ? state.active_model : null}
              offlineBlocked={!!state.offline_mode && p.id !== 'ollama'}
              expanded={open === p.id}
              onToggle={() => setOpen(open === p.id ? null : p.id)}
              onChanged={setState}
            />
          ))}
        </div>

        <p className="mt-6 text-xs leading-relaxed text-muted">
          Keys are encrypted with a key derived from this machine, so copying
          <code className="mx-1 rounded bg-raised px-1">data/kitab.db</code>
          elsewhere will not expose them. Anything running as you on this computer
          could still read them.
        </p>
      </div>
    </div>
  )
}

function ProviderCard({ preset, saved, isActive, activeModel, offlineBlocked, expanded, onToggle, onChanged }) {
  const [apiKey, setApiKey] = useState('')
  const [baseUrl, setBaseUrl] = useState(saved?.base_url || preset.default_base_url)
  const [models, setModels] = useState(null)
  const [model, setModel] = useState(activeModel || '')
  const [filter, setFilter] = useState('')
  const [busy, setBusy] = useState(null)      // 'save' | 'models' | 'test' | 'use'
  const [note, setNote] = useState(null)      // { ok, text }
  const [confirm, confirmDialog] = useConfirm()

  const hasKey = saved?.has_key
  const ready = hasKey || !preset.needs_key

  // when the card opens and it is already set up, fetch its models
  useEffect(() => {
    if (expanded && ready && models === null) loadModels()
  }, [expanded])   // eslint-disable-line react-hooks/exhaustive-deps

  async function loadModels() {
    setBusy('models'); setNote(null)
    try {
      const { models: list } = await api.listModels(preset.id)
      setModels(list)
      if (!model && list.length) setModel(list[0])
    } catch (e) { setNote({ ok: false, text: e.message }); setModels([]) }
    finally { setBusy(null) }
  }

  async function save() {
    setBusy('save'); setNote(null)
    try {
      const body = {}
      if (apiKey.trim()) body.api_key = apiKey.trim()
      if (preset.editable_url) body.base_url = baseUrl.trim()
      onChanged(await api.saveProvider(preset.id, body))
      setApiKey('')
      setNote({ ok: true, text: 'Saved.' })
      await loadModels()
    } catch (e) { setNote({ ok: false, text: e.message }) }
    finally { setBusy(null) }
  }

  async function test() {
    setBusy('test'); setNote(null)
    try {
      const r = await api.testProvider(preset.id, model || null)
      setNote({ ok: true, text: `Works. ${r.model} replied in ${r.latency_ms} ms.` })
    } catch (e) { setNote({ ok: false, text: e.message }) }
    finally { setBusy(null) }
  }

  async function use() {
    setBusy('use'); setNote(null)
    try {
      onChanged(await api.setActive(preset.id, model))
      setNote({ ok: true, text: 'This provider is now in use.' })
    } catch (e) { setNote({ ok: false, text: e.message }) }
    finally { setBusy(null) }
  }

  async function forget() {
    const ok = await confirm({
      title: `Remove ${preset.label}?`,
      body: 'Your saved key is deleted from the database and scrubbed from the file. You will need to paste it again to use this provider.',
      confirmLabel: 'Remove key',
    })
    if (!ok) return
    try { onChanged(await api.forgetProvider(preset.id)); setModels(null); setModel('') }
    catch (e) { setNote({ ok: false, text: e.message }) }
  }

  const shown = models?.filter((m) => m.toLowerCase().includes(filter.toLowerCase())) ?? []

  return (
    <>
    {confirmDialog}
    <div className={`overflow-hidden rounded-xl border bg-surface transition-colors
                     ${isActive ? 'border-accent/50' : 'border-line'}`}>
      {/* ---- row ---- */}
      <button onClick={onToggle} className="flex w-full items-center gap-3 px-4 py-3 text-left">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="text-sm font-medium text-ink">{preset.label}</span>
            {isActive && (
              <span className="rounded-full bg-accent px-2 py-0.5 text-[10px] font-medium text-paper">
                in use
              </span>
            )}
            {!isActive && hasKey && (
              <span className="rounded-full bg-raised px-2 py-0.5 text-[10px] text-muted">saved</span>
            )}
            {offlineBlocked && (
              <span className="rounded-full bg-danger/10 px-2 py-0.5 text-[10px] text-danger">
                blocked offline
              </span>
            )}
          </div>
          {preset.note && <p className="mt-0.5 truncate text-xs text-muted">{preset.note}</p>}
        </div>
        <span className="text-xs text-muted">{expanded ? '−' : '+'}</span>
      </button>

      {/* ---- expanded ---- */}
      {expanded && (
        <div className="space-y-3 border-t border-line px-4 py-4">
          {saved?.key_unreadable && (
            <p className="rounded-lg border border-danger/30 bg-danger/5 px-3 py-2 text-xs text-danger">
              The saved key cannot be read on this machine. Enter it again.
            </p>
          )}

          {preset.needs_key && (
            <Field label="API key">
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={saved?.masked_key || preset.key_hint || 'Paste your key'}
                className={inputCls}
              />
              {preset.signup && (
                <a href={preset.signup} target="_blank" rel="noreferrer"
                   className="mt-1 inline-block text-[11px] text-accent hover:underline">
                  Get a key →
                </a>
              )}
            </Field>
          )}

          {preset.editable_url && (
            <Field label="Base URL">
              <input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)}
                     placeholder="https://host/v1" className={inputCls} />
            </Field>
          )}

          <div className="flex flex-wrap gap-2">
            <Button variant="primary" onClick={save} busy={busy === 'save'}
                    disabled={preset.needs_key && !apiKey.trim() && !preset.editable_url && !hasKey}>
              Save
            </Button>
            {ready && <Button onClick={loadModels} busy={busy === 'models'}>Refresh models</Button>}
            {ready && <Button onClick={test} busy={busy === 'test'}>Test</Button>}
            {saved && <Button variant="danger" onClick={forget}>Remove</Button>}
          </div>

          {/* ---- model picker ---- */}
          {models !== null && models.length > 0 && (
            <div className="space-y-2 border-t border-line pt-3">
              <Field label={`Model (${models.length} available)`}>
                {models.length > 12 && (
                  <input value={filter} onChange={(e) => setFilter(e.target.value)}
                         placeholder="Filter, e.g. nemotron" className={`${inputCls} mb-2`} />
                )}
                <select value={model} onChange={(e) => setModel(e.target.value)} className={inputCls}>
                  {shown.length === 0 && <option value="">No match</option>}
                  {shown.map((m) => <option key={m} value={m}>{m}</option>)}
                </select>
              </Field>
              <Button variant="primary" onClick={use} busy={busy === 'use'}
                      disabled={!model || (isActive && model === activeModel)}>
                {isActive && model === activeModel ? 'In use' : 'Use this provider'}
              </Button>
            </div>
          )}

          {note && (
            <p className={`text-xs leading-relaxed ${note.ok ? 'text-accent' : 'text-danger'}`}>
              {note.text}
            </p>
          )}
        </div>
      )}
    </div>
    </>
  )
}

const inputCls =`w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm
                  outline-none placeholder:text-muted/60 focus:border-accent`

function Field({ label, children }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-medium text-muted">{label}</span>
      {children}
    </label>
  )
}
