/* The one place that talks to the FastAPI backend. */

async function req(path, opts = {}) {
  const isForm = opts.body instanceof FormData
  const res = await fetch(`/api${path}`, {
    ...opts,
    headers: isForm ? undefined : { 'Content-Type': 'application/json', ...opts.headers },
  })

  if (!res.ok) {
    // FastAPI puts its error message in "detail"
    let msg = `${res.status} ${res.statusText}`
    try {
      const body = await res.json()
      if (body?.detail) msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch { /* not JSON, never mind */ }
    throw new Error(msg)
  }
  return res.status === 204 ? null : res.json()
}

const json = (body) => ({ body: JSON.stringify(body) })

export const api = {
  health: () => req('/health'),

  // --- notebooks ---
  listNotebooks: () => req('/notebooks'),
  getNotebook: (id) => req(`/notebooks/${id}`),
  createNotebook: (title, description = '') =>
    req('/notebooks', { method: 'POST', ...json({ title, description }) }),
  loadSampleNotebook: () => req('/notebooks/sample', { method: 'POST' }),
  importNotebook: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return req('/notebooks/import', { method: 'POST', body: fd })
  },
  async exportNotebook(id, fallbackTitle = 'notebook') {
    const res = await fetch(`/api/notebooks/${id}/export`)
    if (!res.ok) {
      let msg = `${res.status} ${res.statusText}`
      try {
        const body = await res.json()
        if (body?.detail) msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
      } catch { /* not JSON */ }
      throw new Error(msg)
    }
    const blob = await res.blob()
    const disp = res.headers.get('Content-Disposition') || ''
    const utf8Match = disp.match(/filename\*=UTF-8''([^;]+)/i)
    const asciiMatch = disp.match(/filename="([^"]+)"/)
    const filename = utf8Match
      ? decodeURIComponent(utf8Match[1])
      : (asciiMatch ? asciiMatch[1] : `${fallbackTitle}.kitab`)
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  },
  renameNotebook: (id, title) => req(`/notebooks/${id}`, { method: 'PUT', ...json({ title }) }),
  deleteNotebook: (id) => req(`/notebooks/${id}`, { method: 'DELETE' }),

  // --- sources ---
  listSources: (id) => req(`/notebooks/${id}/sources`),
  uploadSource: (id, file) => {
    const fd = new FormData()
    fd.append('file', file)
    return req(`/notebooks/${id}/sources/upload`, { method: 'POST', body: fd })
  },
  addUrlSource: (id, url) =>
    req(`/notebooks/${id}/sources/url`, { method: 'POST', ...json({ url }) }),
  addTextSource: (id, title, content) =>
    req(`/notebooks/${id}/sources/text`, { method: 'POST', ...json({ title, content }) }),
  deleteSource: (sid) => req(`/sources/${sid}`, { method: 'DELETE' }),
  sourceChunks: (sid) => req(`/sources/${sid}/chunks`),

  /*
    Grounded chat. The answer streams in over SSE, so we read the body
    ourselves -- EventSource cannot POST.

    Calls onSources once, then onDelta for every piece of text.
    Returns a function that aborts the request.
  */
  chatStream(nbId, question, sourceIds, history, { onSources, onDelta, onError, onDone }) {
    const ctrl = new AbortController()

    ;(async () => {
      try {
        const res = await fetch(`/api/notebooks/${nbId}/chat`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question, source_ids: sourceIds, history: history ?? [] }),
          signal: ctrl.signal,
        })

        if (!res.ok) {
          let msg = `${res.status} ${res.statusText}`
          let needsSetup = res.status === 409
          try { const b = await res.json(); if (b?.detail) msg = b.detail } catch { /* not JSON */ }
          onError?.(msg, needsSetup)
          return
        }

        const reader = res.body.getReader()
        const decoder = new TextDecoder()
        let buffer = ''
        let doneCalled = false
        const finish = () => {
          if (doneCalled) return
          doneCalled = true
          onDone?.()
        }

        while (true) {
          const { done, value } = await reader.read()
          if (done) break
          buffer += decoder.decode(value, { stream: true })

          // SSE frames are separated by a blank line
          const frames = buffer.split('\n\n')
          buffer = frames.pop() ?? ''

          for (const frame of frames) {
            const line = frame.split('\n').find((l) => l.startsWith('data: '))
            if (!line) continue
            const evt = JSON.parse(line.slice(6))
            if (evt.type === 'sources') onSources?.(evt.sources, evt.model)
            else if (evt.type === 'delta') onDelta?.(evt.text)
            else if (evt.type === 'error') onError?.(evt.message, false)
            else if (evt.type === 'done') finish()
          }
        }
        finish()
      } catch (e) {
        if (e.name !== 'AbortError') onError?.(e.message, false)
      }
    })()

    return () => ctrl.abort()
  },

  // --- chat history ---
  listMessages: (id) => req(`/notebooks/${id}/messages`),
  clearMessages: (id) => req(`/notebooks/${id}/messages`, { method: 'DELETE' }),

  // --- notes ---
  listNotes: (id) => req(`/notebooks/${id}/notes`),
  createNote: (id, title, content) =>
    req(`/notebooks/${id}/notes`, { method: 'POST', ...json({ title, content }) }),
  updateNote: (noteId, title, content) =>
    req(`/notes/${noteId}`, { method: 'PUT', ...json({ title, content }) }),
  deleteNote: (noteId) => req(`/notes/${noteId}`, { method: 'DELETE' }),

  // --- study aids ---
  listAids: (id) => req(`/notebooks/${id}/study`),
  generateAid: (id, kind, sourceIds = null) =>
    req(`/notebooks/${id}/study`, { method: 'POST', ...json({ kind, source_ids: sourceIds }) }),
  deleteAid: (aidId) => req(`/study/${aidId}`, { method: 'DELETE' }),

  // --- audio overviews ---
  listAudio: (id) => req(`/notebooks/${id}/audio`),
  createAudio: (id, sourceIds = null, language = 'en') =>
    req(`/notebooks/${id}/audio`, { method: 'POST', ...json({ source_ids: sourceIds, language }) }),
  getAudio: (audioId) => req(`/audio/${audioId}`),
  deleteAudio: (audioId) => req(`/audio/${audioId}`, { method: 'DELETE' }),

  // --- settings / providers ---
  getSettings: () => req('/settings'),
  saveProvider: (pid, body) => req(`/settings/providers/${pid}`, { method: 'PUT', ...json(body) }),
  forgetProvider: (pid) => req(`/settings/providers/${pid}`, { method: 'DELETE' }),
  listModels: (pid) => req(`/settings/providers/${pid}/models`),
  testProvider: (pid, model) => req(`/settings/providers/${pid}/test`, { method: 'POST', ...json({ model }) }),
  setActive: (provider, model) => req('/settings/active', { method: 'PUT', ...json({ provider, model }) }),
  setOffline: (enabled) => req('/settings/offline', { method: 'PUT', ...json({ enabled }) }),

  // --- search: 'hybrid' | 'semantic' | 'keyword' ---
  search: (id, question, sourceIds = null, mode = 'hybrid', k = 5) =>
    req(`/notebooks/${id}/search`, {
      method: 'POST',
      ...json({ question, source_ids: sourceIds, mode, k }),
    }),
}
