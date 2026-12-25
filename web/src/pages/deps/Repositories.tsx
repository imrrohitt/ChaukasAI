import { useState } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type Connection, type Repository, type RepositoryList } from '../../api/deps'
import { linkTo, navigate } from '../../router'
import { Score } from './shared'

const PAGE_SIZE = 15
const ADDED = '@added'

export default function Repositories({ data, accounts, loading, canScan, canManage, onRefresh, onChanged }: {
  data: RepositoryList | null
  accounts: Connection[]
  loading: boolean
  canScan: boolean
  canManage: boolean
  onRefresh: () => void
  onChanged: () => void
}) {
  const [search, setSearch] = useState('')
  const [source, setSource] = useState('')
  const [hideForks, setHideForks] = useState(false)
  const [page, setPage] = useState(0)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  async function act(key: string, work: () => Promise<void>) {
    setBusy(key)
    setError('')
    try {
      await work()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy('')
    }
  }

  const scan = (repo: Repository) =>
    act(repo.full_name, async () => {
      const started = await depsApi.startScan(repo.full_name)
      navigate(`/deps/scans/${started.id}`)
    })

  const remove = (repo: Repository) =>
    act(repo.full_name, async () => {
      await depsApi.removeRepository(repo.added_id!)
      onChanged()
    })

  // A disconnected account must not stay selected.
  const selected = source === ADDED || accounts.some((a) => a.login === source) ? source : ''
  const all = data?.repositories ?? []
  const matches = all.filter(
    (r) =>
      `${r.full_name} ${r.description ?? ''}`.toLowerCase().includes(search.toLowerCase()) &&
      (!selected || (selected === ADDED ? r.added_id !== null : r.account === selected)) &&
      !(hideForks && r.fork),
  )
  const pages = Math.max(1, Math.ceil(matches.length / PAGE_SIZE))
  const current = Math.min(page, pages - 1)
  const visible = matches.slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE)

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Repositories {data && <span className="pill">{all.length}</span>}</h2>
        <button type="button" className="btn-ghost" onClick={onRefresh} disabled={loading}>
          {loading ? 'Loading…' : 'Refresh'}
        </button>
      </div>

      <div className="filters">
        <input
          aria-label="Search repositories"
          placeholder="Search by name or description"
          value={search}
          onChange={(e) => { setSearch(e.target.value); setPage(0) }}
        />
        <select aria-label="Source" value={selected} onChange={(e) => { setSource(e.target.value); setPage(0) }}>
          <option value="">All sources</option>
          {accounts.map((a) => <option key={a.id} value={a.login}>{a.login}</option>)}
          <option value={ADDED}>Added by link</option>
        </select>
        <label>
          <input type="checkbox" checked={hideForks} onChange={(e) => { setHideForks(e.target.checked); setPage(0) }} />
          Hide forks
        </label>
      </div>

      {error && <div className="auth-error" role="alert">{error}</div>}
      {data?.errors.map((message) => <div key={message} className="auth-error" role="alert">{message}</div>)}

      {!data ? (
        <p className="muted">{loading ? 'Loading repositories…' : 'Repositories could not be loaded.'}</p>
      ) : !visible.length ? (
        <p className="muted">{all.length ? 'No repository matches these filters.' : 'No repositories yet.'}</p>
      ) : (
        <ul className="rows">
          {visible.map((repo) => (
            <li key={repo.full_name}>
              <div>
                <a href={repo.html_url} target="_blank" rel="noreferrer"><strong>{repo.full_name}</strong></a>
                {repo.added_id !== null && <span className="tag">added</span>}
                {repo.fork && <span className="tag">fork</span>}
                {repo.archived && <span className="tag">archived</span>}
                {repo.description && <small>{repo.description}</small>}
                <small>
                  {[repo.language, repo.pushed_at && `updated ${new Date(repo.pushed_at).toLocaleDateString()}`]
                    .filter(Boolean)
                    .join(' · ')}
                </small>
              </div>
              {repo.latest_scan && (
                <>
                  <Score scan={repo.latest_scan} />
                  <a className="btn-ghost" {...linkTo(`/deps/scans/${repo.latest_scan.id}`)}>View report</a>
                </>
              )}
              {canManage && repo.added_id !== null && (
                <button type="button" className="btn-ghost" disabled={!!busy} onClick={() => remove(repo)}>Remove</button>
              )}
              {canScan && (
                <button type="button" className="btn-primary small" disabled={!!busy} onClick={() => scan(repo)}>
                  {busy === repo.full_name ? 'Working…' : 'Run scan'}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {pages > 1 && (
        <div className="pager">
          <button type="button" className="btn-ghost" disabled={current === 0} onClick={() => setPage(current - 1)}>Previous</button>
          <span>Page {current + 1} of {pages}</span>
          <button type="button" className="btn-ghost" disabled={current === pages - 1} onClick={() => setPage(current + 1)}>Next</button>
        </div>
      )}
      {!!data?.truncated.length && (
        <p className="muted">
          Only the 300 most recently updated repositories are listed for {data.truncated.join(', ')}. Add others by link.
        </p>
      )}
    </section>
  )
}
