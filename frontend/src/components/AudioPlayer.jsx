import { useEffect, useRef, useState } from 'react'
import { Icon } from './ui.jsx'

const time = (s) => {
  if (!Number.isFinite(s)) return '0:00'
  const m = Math.floor(s / 60)
  return `${m}:${String(Math.floor(s % 60)).padStart(2, '0')}`
}

const SPEEDS = [1, 1.25, 1.5, 2]

export const HOSTS_BY_LANG = {
  en: { A: 'Maya', B: 'Sam' },
  ur: { A: 'Zara', B: 'Bilal' },
  hi: { A: 'Ananya', B: 'Kabir' },
}

/*
  A compact player that lives in the panel, so you can keep reading and
  browsing while the episode plays.
*/
export default function AudioPlayer({ audio, onOpenTranscript, onDelete }) {
  const ref = useRef(null)
  const [playing, setPlaying] = useState(false)
  const [at, setAt] = useState(0)
  const [length, setLength] = useState(audio.duration_sec || 0)
  const [speed, setSpeed] = useState(1)

  // a different episode means a fresh element
  useEffect(() => {
    setPlaying(false)
    setAt(0)
    setLength(audio.duration_sec || 0)
  }, [audio.id, audio.duration_sec])

  function toggle() {
    const el = ref.current
    if (!el) return
    if (el.paused) { el.play(); setPlaying(true) }
    else { el.pause(); setPlaying(false) }
  }

  function seek(e) {
    const el = ref.current
    if (!el || !length) return
    const box = e.currentTarget.getBoundingClientRect()
    el.currentTime = ((e.clientX - box.left) / box.width) * length
  }

  function cycleSpeed() {
    const next = SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length]
    setSpeed(next)
    if (ref.current) ref.current.playbackRate = next
  }

  const pct = length ? (at / length) * 100 : 0

  return (
    <div className="rounded-xl border border-line bg-paper p-3">
      <audio
        ref={ref}
        src={`/api/audio/${audio.id}/file`}
        preload="metadata"
        onTimeUpdate={(e) => setAt(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => {
          // a WAV written by hand can report Infinity until it is buffered
          const d = e.currentTarget.duration
          if (Number.isFinite(d) && d > 0) setLength(d)
        }}
        onEnded={() => { setPlaying(false); setAt(0) }}
      />

      <div className="flex items-start gap-2">
        <button
          onClick={toggle}
          className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full
                     bg-accent text-paper hover:opacity-90"
          title={playing ? 'Pause' : 'Play'}
        >
          {playing ? <Icon.Pause width={14} height={14} /> : <Icon.PlayArrow width={14} height={14} />}
        </button>

        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            <p dir="auto" className="min-w-0 flex-1 truncate text-xs font-medium text-ink">
              {audio.title}
            </p>
            <span className="shrink-0 rounded bg-raised px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-muted">
              {(audio.language || 'en').toUpperCase()}
            </span>
          </div>

          <div onClick={seek}
               className="mt-2 h-1.5 cursor-pointer rounded-full bg-line"
               title="Seek">
            <div className="h-full rounded-full bg-accent transition-[width] duration-150"
                 style={{ width: `${pct}%` }} />
          </div>

          <div className="mt-1.5 flex items-center gap-2 text-[10px] text-muted">
            <span className="tabular-nums">{time(at)} / {time(length)}</span>
            <button onClick={cycleSpeed} className="rounded px-1 hover:bg-raised hover:text-ink">
              {speed}x
            </button>
            <button onClick={onOpenTranscript} className="rounded px-1 hover:bg-raised hover:text-ink">
              Transcript
            </button>
            <a href={`/api/audio/${audio.id}/file`} download={`${audio.title}.wav`}
               className="rounded px-1 hover:bg-raised hover:text-ink">
              Save
            </a>
            <button onClick={onDelete}
                    className="ml-auto rounded px-1 hover:bg-raised hover:text-danger">
              <Icon.Trash width={12} height={12} />
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

/* The script, readable, with the two hosts told apart. */
export function TranscriptView({ script, title, language = 'en', onClose, onSaveNote }) {
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const NAMES = HOSTS_BY_LANG[language] ?? HOSTS_BY_LANG.en

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-6"
         onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}
           className="flex h-full max-h-[80vh] w-full max-w-2xl flex-col overflow-hidden
                      rounded-2xl border border-line bg-surface shadow-xl">
        <div className="flex items-center gap-2 border-b border-line px-4 py-3">
          <Icon.Audio className="shrink-0 text-accent" />
          <p dir="auto" className="truncate font-serif text-lg text-ink">{title}</p>
          {onSaveNote && (
            <button onClick={onSaveNote}
                    className="ml-auto shrink-0 text-[11px] text-muted hover:text-accent">
              Save to notes
            </button>
          )}
          <button onClick={onClose}
                  className="rounded p-1 text-muted hover:bg-raised hover:text-ink">
            <Icon.X />
          </button>
        </div>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-5">
          {script?.map((turn, i) => (
            <div key={i}>
              <p className={`mb-0.5 text-[11px] font-semibold uppercase tracking-wider
                             ${turn.speaker === 'A' ? 'text-accent' : 'text-muted'}`}>
                {NAMES[turn.speaker] ?? turn.speaker}
              </p>
              <p dir="auto" className="text-sm leading-relaxed text-ink">{turn.line}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
