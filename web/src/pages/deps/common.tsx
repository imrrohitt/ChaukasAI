import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type Repository, type Source, type Token } from '../../api/deps'
import { useAuth } from '../../auth/AuthContext'
import { isScanning } from './shared'
import './deps.css'

export interface DepsData {
  tokens: Token[]
  sources: Source[]
  repositories: Repository[]
  worker: boolean
}

/** Everything the Deps pages show, refreshed every 2s while a background job is queued or running. */
export function useDeps() {
  const { user } = useAuth()
  const [data, setData] = useState<DepsData | null>(null)
  const [error, setError] = useState('')

  const reload = useCallback(async () => {
    try {
      const [tokens, sources, repositories, status] = await Promise.all([
        depsApi.tokens(), depsApi.sources(), depsApi.repositories(), depsApi.status(),
      ])
      setData({ tokens, sources, repositories, worker: status.worker })
      setError('')
    } catch (e) {
      setError(errorMessage(e))
    }
  }, [])

  useEffect(() => {
    void reload()
  }, [reload])

  const active =
    !!data &&
    (data.sources.some((s) => s.sync_status === 'queued' || s.sync_status === 'syncing') ||
      data.repositories.some((r) => isScanning(r.latest_scan)))
  useEffect(() => {
    if (!active) return
    const timer = window.setTimeout(reload, 2000)
    return () => window.clearTimeout(timer)
  }, [active, data, reload])

  const can = (action: string) => !!user?.full_access || !!user?.permissions?.includes(`deps:${action}`)
  return { data, error, reload, can }
}

export function PageHead({ title, text, worker, children }: {
  title: string
  text: string
  worker?: boolean
  children?: ReactNode
}) {
  return (
    <header className="page-head">
      <div>
        <h1>{title}</h1>
        <p>{text}</p>
      </div>
      <div className="actions">
        {worker !== undefined && (
          <span className={`worker ${worker ? 'on' : ''}`} title={worker ? 'Celery worker is running' : 'Start it with: python manage.py worker. Until then jobs run inside the web server.'}>
            {worker ? 'Background worker running' : 'Background worker off'}
          </span>
        )}
        {children}
      </div>
    </header>
  )
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal()
  }, [])
  return (
    <dialog ref={dialog} className="modal" onClose={onClose} aria-label={title}>
      <div className="modal-head">
        <h2>{title}</h2>
        <button type="button" className="btn-ghost" aria-label="Close" onClick={onClose}>✕</button>
      </div>
      {children}
    </dialog>
  )
}

/** Runs one action at a time and keeps its error or success message. */
export function useAction(after: () => Promise<void>) {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ text: string; bad?: boolean } | null>(null)

  async function run(work: () => Promise<string | void>) {
    setBusy(true)
    setMessage(null)
    try {
      const text = await work()
      await after()
      if (text) setMessage({ text })
      return true
    } catch (e) {
      setMessage({ text: errorMessage(e), bad: true })
      return false
    } finally {
      setBusy(false)
    }
  }

  const note = message && (
    <div className={message.bad ? 'auth-error' : 'notice'} role={message.bad ? 'alert' : 'status'}>{message.text}</div>
  )
  return { busy, run, note }
}
