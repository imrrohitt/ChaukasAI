import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type Repository, type Source, type Token } from '../../api/deps'
import { useAuth } from '../../auth/AuthContext'
import AddSource from './AddSource'
import Repositories from './Repositories'
import { isScanning } from './shared'
import Sources from './Sources'
import Tokens from './Tokens'
import './deps.css'

function Cooldown({ canManage }: { canManage: boolean }) {
  const [days, setDays] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    depsApi.settings().then((s) => setDays(String(s.cooldown_days))).catch((e) => setMessage(errorMessage(e)))
  }, [])

  async function save(event: FormEvent) {
    event.preventDefault()
    try {
      await depsApi.updateSettings(Number(days))
      setMessage('Saved')
    } catch (e) {
      setMessage(errorMessage(e))
    }
  }

  return (
    <form className="cooldown" onSubmit={save}>
      <label htmlFor="cooldown">Cooldown (days)</label>
      <input id="cooldown" type="number" min={0} max={90} required value={days} disabled={!canManage} onChange={(e) => { setDays(e.target.value); setMessage('') }} />
      {canManage && <button className="btn-ghost">Save</button>}
      <small role="status">{message}</small>
    </form>
  )
}

interface Data {
  tokens: Token[]
  sources: Source[]
  repositories: Repository[]
  worker: boolean
}

type Tab = 'repositories' | 'sources' | 'tokens'

export default function DepsPage() {
  const { user } = useAuth()
  const can = (action: string) => !!user?.full_access || !!user?.permissions?.includes(`deps:${action}`)

  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [tab, setTab] = useState<Tab>('repositories')
  const [sourceId, setSourceId] = useState<number | null>(null)
  const [adding, setAdding] = useState(false)

  const load = useCallback(async () => {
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
    void load()
  }, [load])

  // While a job is queued or running, keep the screen current.
  const active =
    !!data &&
    (data.sources.some((s) => s.sync_status === 'queued' || s.sync_status === 'syncing') ||
      data.repositories.some((r) => isScanning(r.latest_scan)))
  useEffect(() => {
    if (!active) return
    const timer = window.setTimeout(load, 2000)
    return () => window.clearTimeout(timer)
  }, [active, data, load])

  const scanned = data?.repositories.filter((r) => r.latest_scan?.status === 'completed') ?? []
  const vulnerabilities = data?.sources.reduce((n, s) => n + s.vulnerabilities, 0) ?? 0

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Chaukas Deps</h1>
          <p>Check the Python dependencies of your company's GitHub repositories.</p>
        </div>
        <div className="actions">
          {data && (
            <span className={`worker ${data.worker ? 'on' : ''}`} title={data.worker ? 'Celery worker is running' : 'Start it with: python manage.py worker. Until then jobs run inside the web server.'}>
              {data.worker ? 'Background worker running' : 'Background worker off'}
            </span>
          )}
          {can('manage') && data && (
            <button type="button" className="btn-primary small" onClick={() => setAdding(true)}>+ Add from GitHub</button>
          )}
        </div>
      </header>
      {error && <div className="auth-error" role="alert">{error}</div>}

      {!data ? (
        !error && <p className="muted">Loading…</p>
      ) : !data.sources.length && !data.tokens.length ? (
        <div className="empty">
          <h2>Connect your first GitHub repositories</h2>
          <ol className="how">
            <li><b>1</b>Add a GitHub token, or pick a saved one</li>
            <li><b>2</b>Paste an organization, user or repository link</li>
            <li><b>3</b>Repositories are fetched in the background; then scan them</li>
          </ol>
          {can('manage') ? (
            <button type="button" className="btn-primary small" onClick={() => setAdding(true)}>+ Add from GitHub</button>
          ) : (
            <p className="muted">Ask a workspace admin to connect GitHub.</p>
          )}
        </div>
      ) : (
        <>
          <div className="stats">
            <div className="stat"><span>Tokens saved</span><b>{data.tokens.length}</b></div>
            <div className="stat"><span>Sources connected</span><b>{data.sources.length}</b></div>
            <div className="stat"><span>Repositories fetched</span><b>{data.repositories.length}</b></div>
            <div className="stat"><span>Repositories scanned</span><b>{scanned.length}</b></div>
            <div className="stat"><span>Vulnerabilities found</span><b className={vulnerabilities ? 'bad' : ''}>{vulnerabilities}</b></div>
          </div>
          <div className="tabs-row">
            <nav className="tabs" aria-label="Sections">
              {([
                ['repositories', 'Repositories', data.repositories.length],
                ['sources', 'Sources', data.sources.length],
                ['tokens', 'Tokens', data.tokens.length],
              ] as const).map(([key, label, count]) => (
                <button key={key} type="button" className={tab === key ? 'on' : ''} aria-current={tab === key ? 'page' : undefined} onClick={() => setTab(key)}>
                  {label} <span>{count}</span>
                </button>
              ))}
            </nav>
            <Cooldown canManage={can('manage')} />
          </div>
          {tab === 'repositories' && (
            <Repositories repositories={data.repositories} sources={data.sources} sourceId={sourceId} onSourceChange={setSourceId} canScan={can('scan')} onChanged={load} />
          )}
          {tab === 'sources' && (
            <Sources sources={data.sources} canScan={can('scan')} canManage={can('manage')} onChanged={load} onView={(id) => { setSourceId(id); setTab('repositories') }} />
          )}
          {tab === 'tokens' && <Tokens tokens={data.tokens} sources={data.sources} canManage={can('manage')} onChanged={load} />}
        </>
      )}

      {adding && data && (
        <AddSource tokens={data.tokens} sources={data.sources} onChanged={load} onClose={() => { setAdding(false); setTab('repositories') }} />
      )}
    </>
  )
}
