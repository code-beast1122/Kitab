/* Small reusable UI pieces + inline SVG icons (no icon library -- must work offline). */

const ico = { width: 16, height: 16, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor',
              strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round' }

export const Icon = {
  Book:  (p) => <svg {...ico} {...p}><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>,
  Plus:  (p) => <svg {...ico} {...p}><path d="M12 5v14M5 12h14"/></svg>,
  Trash: (p) => <svg {...ico} {...p}><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/></svg>,
  File:  (p) => <svg {...ico} {...p}><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></svg>,
  Send:  (p) => <svg {...ico} {...p}><path d="M22 2 11 13M22 2l-7 20-4-9-9-4z"/></svg>,
  Back:  (p) => <svg {...ico} {...p}><path d="M19 12H5M12 19l-7-7 7-7"/></svg>,
  Audio: (p) => <svg {...ico} {...p}><path d="M3 12v2M7 8v10M11 5v14M15 9v6M19 11v2"/></svg>,
  Note:  (p) => <svg {...ico} {...p}><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h5"/></svg>,
  X:     (p) => <svg {...ico} {...p}><path d="M18 6 6 18M6 6l12 12"/></svg>,
  Gear:  (p) => <svg {...ico} {...p}><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.6a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>,
  Check: (p) => <svg {...ico} {...p}><path d="M20 6 9 17l-5-5"/></svg>,
  Alert: (p) => <svg {...ico} {...p}><circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16h.01"/></svg>,
  Link:  (p) => <svg {...ico} {...p}><path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/></svg>,
  Globe: (p) => <svg {...ico} {...p}><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 0 1 0 18 15 15 0 0 1 0-18z"/></svg>,
  Play:  (p) => <svg {...ico} {...p}><rect x="2" y="4" width="20" height="16" rx="4"/><path d="m10 9 5 3-5 3z"/></svg>,
  Doc:   (p) => <svg {...ico} {...p}><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M9 13h6M9 17h4"/></svg>,
  Edit:  (p) => <svg {...ico} {...p}><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>,
  Paste: (p) => <svg {...ico} {...p}><rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/></svg>,
  PlayArrow:(p) => <svg {...ico} {...p} fill="currentColor"><path d="M6 4l14 8-14 8z"/></svg>,
  Pause: (p) => <svg {...ico} {...p} fill="currentColor"><path d="M7 4h4v16H7zM13 4h4v16h-4z"/></svg>,
  Search:(p) => <svg {...ico} {...p}><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg>,
  Download:(p) => <svg {...ico} {...p}><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/></svg>,
  Upload:(p) => <svg {...ico} {...p}><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5"/><path d="M12 3v12"/></svg>,
}

export function Spinner({ className = '' }) {
  return (
    <svg className={`animate-spin ${className}`} width="16" height="16" viewBox="0 0 24 24" fill="none">
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="2.5" opacity="0.2" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
    </svg>
  )
}

const VARIANTS = {
  primary: 'bg-accent text-paper hover:opacity-90',
  ghost:   'text-muted hover:bg-raised hover:text-ink',
  outline: 'border border-line text-ink hover:bg-raised',
  danger:  'text-danger hover:bg-danger/10',
  destructive: 'bg-danger text-white hover:opacity-90',
}

export function Button({ ref, variant = 'outline', className = '', busy, children, ...props }) {
  return (
    <button
      ref={ref}
      {...props}
      disabled={props.disabled || busy}
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-3 py-1.5
                  text-sm font-medium transition-colors disabled:opacity-50
                  disabled:cursor-not-allowed focus-visible:outline-2
                  focus-visible:outline-offset-2 focus-visible:outline-accent
                  ${VARIANTS[variant]} ${className}`}
    >
      {busy ? <Spinner /> : children}
    </button>
  )
}

/* Panel header -- keeps all three columns consistent */
export function PanelHeader({ icon, title, count, action }) {
  return (
    <div className="flex items-center gap-2 border-b border-line px-4 py-3">
      <span className="text-muted">{icon}</span>
      <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">{title}</h2>
      {count != null && (
        <span className="rounded-full bg-raised px-1.5 text-[11px] text-muted">{count}</span>
      )}
      <div className="ml-auto">{action}</div>
    </div>
  )
}

export function Empty({ icon, title, hint }) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-10 text-center">
      <span className="text-line [&>svg]:h-8 [&>svg]:w-8">{icon}</span>
      <p className="text-sm font-medium text-ink">{title}</p>
      {hint && <p className="max-w-xs text-xs leading-relaxed text-muted">{hint}</p>}
    </div>
  )
}

export function ErrorNote({ error, onDismiss }) {
  if (!error) return null
  return (
    <div className="m-3 flex items-start gap-2 rounded-lg border border-danger/30 bg-danger/5 px-3 py-2">
      <p className="flex-1 text-xs leading-relaxed text-danger">{String(error)}</p>
      {onDismiss && (
        <button onClick={onDismiss} className="text-danger/60 hover:text-danger"><Icon.X width={14} height={14} /></button>
      )}
    </div>
  )
}
