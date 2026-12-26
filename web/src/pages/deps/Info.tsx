import { useEffect, useId, useRef, useState, type ReactNode } from 'react'

const WIDTH = 280

/** A small "i" that explains a term: opens on hover, keyboard focus or tap; Escape closes it. */
export default function Info({ label, children }: { label: string; children: ReactNode }) {
  const id = useId()
  const button = useRef<HTMLButtonElement>(null)
  const [place, setPlace] = useState<{ left: number; top?: number; bottom?: number } | null>(null)

  function open() {
    const box = button.current!.getBoundingClientRect()
    const left = Math.max(8, Math.min(box.left - 12, window.innerWidth - WIDTH - 8))
    // Open upwards near the bottom of the window.
    setPlace(box.bottom > window.innerHeight - 220 ? { left, bottom: window.innerHeight - box.top + 6 } : { left, top: box.bottom + 6 })
  }
  const close = () => setPlace(null)

  useEffect(() => {
    if (!place) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && close()
    window.addEventListener('keydown', onKey)
    window.addEventListener('scroll', close, true)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('scroll', close, true)
    }
  }, [place])

  return (
    <span className="info" onMouseEnter={open} onMouseLeave={close}>
      <button ref={button} type="button" aria-label={`What is ${label}?`} aria-describedby={place ? id : undefined} onClick={open} onFocus={open} onBlur={close}>
        i
      </button>
      {place && (
        <span id={id} role="tooltip" className="info-box" style={{ ...place, width: WIDTH }}>
          {children}
        </span>
      )}
    </span>
  )
}
