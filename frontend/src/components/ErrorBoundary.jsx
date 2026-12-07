import { Component } from 'react'

/*
  Catches a render crash and shows what happened.

  Without this, one undefined component blanks the entire window with no
  hint of why -- which is exactly what happened when AudioProgress was
  missing. A white screen tells you nothing; this tells you the error.
*/
export default class ErrorBoundary extends Component {
  state = { error: null }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    console.error('[Kitab] render error:', error, info.componentStack)
  }

  render() {
    if (!this.state.error) return this.props.children

    return (
      <div className="flex h-full items-center justify-center p-8">
        <div className="max-w-md rounded-2xl border border-danger/30 bg-danger/5 p-6">
          <h2 className="font-serif text-lg text-ink">Something broke</h2>
          <p className="mt-2 text-sm leading-relaxed text-muted">
            The interface hit an error and stopped. Your notebooks and sources are safe.
          </p>
          <pre className="mt-3 overflow-x-auto rounded-lg bg-paper p-3 text-[11px] text-danger">
            {String(this.state.error?.message || this.state.error)}
          </pre>
          <button
            onClick={() => window.location.reload()}
            className="mt-4 rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-paper
                       hover:opacity-90"
          >
            Reload
          </button>
        </div>
      </div>
    )
  }
}
