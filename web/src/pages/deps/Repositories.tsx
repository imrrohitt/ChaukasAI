import { useState } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type Repository, type Source, type Token } from '../../api/deps'
import { linkTo } from '../../router'
import { ago, isScanning, Score } from './shared'

const PAGE_SIZE = 20

export default function Repositories({ repositories, sources, tokens, canScan, canManage, onChanged }: {
  repositories: Repository[]
  sources: Source[]
  tokens: Token[]
  canScan: boolean
  canManage: boolean
  onChanged: () => Promise<void>
}) {
  const [search, setSearch] = useState('')
  const [hideForks, setHideForks] = useState(false)
  const [page, setPage] = useState(0)
  const [busy, setBusy] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [sourceId, setSourceId] = useState<number | null>(null)
  const [notice, setNotice] = useState('')

  /** Change which token reads one repository ("" goes back to the source's token). */
  async function remap(repo: Repository, value: string) {
    setError('')
    setNotice('')
    try {
      const result = await depsApi.mapRepositories(value ? Number(value) : null, [repo.full_name])
      if (result.failed.length) setError(result.failed.join('; '))
      else setNotice(`${repo.full_name} now uses ${tokens.find((t) => String(t.id) === value)?.name ?? 'the default access'}.`)
      await onChanged()
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  async function scan(repo: Repository) {
    setBusy(repo.id)
    setError('')
    try {
      await depsApi.startScan(repo.id)
      await onChanged()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(null)
    }
  }

  // A disconnected source must not stay selected.
  const selected = sources.some((s) => s.id === sourceId) ? sourceId : null
  const matches = repositories.filter(
    (r) =>
      `${r.full_name} ${r.description ?? ''}`.toLowerCase().includes(search.toLowerCase()) &&
      (selected === null || r.source_id === selected) &&
      !(hideForks && r.fork),
  )
  const pages = Math.max(1, Math.ceil(matches.length / PAGE_SIZE))
  const current = Math.min(page, pages - 1)
  const visible = matches.slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE)

  return (
    <section className="panel">
      <div className="filters">
        <input aria-label="Search repositories" placeholder="Search repositories" value={search} onChange={(e) => { setSearch(e.target.value); setPage(0) }} />
        <select aria-label="Source" value={selected ?? ''} onChange={(e) => { setSourceId(e.target.value ? Number(e.target.value) : null); setPage(0) }}>
          <option value="">All sources</option>
          {sources.map((s) => <option key={s.id} value={s.id}>{s.target}</option>)}
        </select>
        <label>
          <input type="checkbox" checked={hideForks} onChange={(e) => { setHideForks(e.target.checked); setPage(0) }} />
          Hide forks
        </label>
      </div>
      {error && <div className="auth-error" role="alert">{error}</div>}
      {notice && <div className="notice" role="status">{notice}</div>}

      {!visible.length ? (
        <p className="muted">{repositories.length ? 'No repository matches these filters.' : 'No repositories fetched yet.'}</p>
      ) : (
        <table className="repos">
          <thead>
            <tr><th>Repository</th><th>Token used</th><th>Last scan</th><th><span className="sr-only">Actions</span></th></tr>
          </thead>
          <tbody>
            {visible.map((repo) => {
              const last = repo.latest_scan
              const done = last?.status === 'completed'
              return (
                <tr key={repo.id}>
                  <td>
                    <a {...linkTo(`/deps/repos/${repo.id}`)}><strong>{repo.full_name}</strong></a>
                    <a className="external" href={repo.html_url} target="_blank" rel="noreferrer" aria-label={`Open ${repo.full_name} on GitHub`}>↗</a>
                    {repo.private && <span className="tag private">private</span>}
                    {repo.fork && <span className="tag">fork</span>}
                    {repo.archived && <span className="tag">archived</span>}
                    <small>{[repo.language, repo.pushed_at && `pushed ${ago(repo.pushed_at)}`].filter(Boolean).join(' · ')}</small>
                  </td>
                  <td data-label="Token used">
                    {canManage ? (
                      <select className="map" aria-label={`Token for ${repo.full_name}`} value={repo.mapped ? String(repo.token_id) : ''} onChange={(e) => remap(repo, e.target.value)}>
                        <option value="">
                          {`Default: ${sources.find((x) => x.id === repo.source_id)?.token?.name ?? 'public, no token'}`}
                        </option>
                        {tokens.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                      </select>
                    ) : repo.token_name ? <>🔑 {repo.token_name}</> : '🌐 Public'}
                    <small>from {repo.source}</small>
                  </td>
                  <td data-label="Last scan">
                    {last ? <Score scan={last} /> : <span className="pill">Not scanned</span>}
                    {last && !isScanning(last) && (
                      <small>
                        {done && last.summary.files?.length
                          ? `${last.summary.files.length} requirements file${last.summary.files.length > 1 ? 's' : ''} · ${last.summary.package_count} package${last.summary.package_count === 1 ? '' : 's'} · `
                          : ''}
                        {ago(last.finished_at)}
                      </small>
                    )}
                    {last?.status === 'failed' && <small className="bad">{last.error}</small>}
                  </td>
                  <td>
                    <div className="actions end">
                      {last && <a className="btn-ghost" {...linkTo(`/deps/scans/${last.id}`)}>Report</a>}
                      {repo.scan_count > 0 && <a className="btn-ghost" {...linkTo(`/deps/repos/${repo.id}`)}>History ({repo.scan_count})</a>}
                      {canScan && (
                        <button type="button" className="btn-primary small" disabled={busy !== null || isScanning(last)} onClick={() => scan(repo)}>
                          {last ? 'Scan again' : 'Scan'}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}

      {pages > 1 && (
        <div className="pager">
          <button type="button" className="btn-ghost" disabled={current === 0} onClick={() => setPage(current - 1)}>Previous</button>
          <span>Page {current + 1} of {pages} · {matches.length} repositories</span>
          <button type="button" className="btn-ghost" disabled={current === pages - 1} onClick={() => setPage(current + 1)}>Next</button>
        </div>
      )}
    </section>
  )
}
