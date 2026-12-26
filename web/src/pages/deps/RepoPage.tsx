import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type History, type Run, type Severity } from '../../api/deps'
import { useAuth } from '../../auth/AuthContext'
import { linkTo } from '../../router'
import { ScoreHelp } from './glossary'
import Info from './Info'
import ScoreTrend from './ScoreTrend'
import { isScanning, Score } from './shared'
import './deps.css'

const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low']

function Change({ run }: { run: Run }) {
  if (run.score_change === null) return null
  if (run.score_change === 0) return <small>no change</small>
  const up = run.score_change > 0
  return <small className={up ? 'up' : 'bad'}>{up ? '▲' : '▼'} {Math.abs(run.score_change)}</small>
}

export default function RepoPage({ repositoryId }: { repositoryId: number }) {
  const { user } = useAuth()
  const canScan = !!user?.full_access || !!user?.permissions?.includes('deps:scan')
  const [data, setData] = useState<History | null>(null)
  const [error, setError] = useState('')
  const [starting, setStarting] = useState(false)

  const load = useCallback(async () => {
    try {
      setData(await depsApi.history(repositoryId))
      setError('')
    } catch (e) {
      setError(errorMessage(e))
    }
  }, [repositoryId])

  useEffect(() => {
    void load()
  }, [load])

  const running = !!data?.runs.some(isScanning)
  useEffect(() => {
    if (!running) return
    const timer = window.setTimeout(load, 2000)
    return () => window.clearTimeout(timer)
  }, [running, data, load])

  async function scan() {
    setStarting(true)
    try {
      await depsApi.startScan(repositoryId)
      await load()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setStarting(false)
    }
  }

  const back = <a className="btn-ghost" {...linkTo('/deps/repositories')}>← Repositories</a>
  if (!data) return error ? <>{back}<div className="auth-error" role="alert">{error}</div></> : <p className="muted">Loading…</p>

  const { repository, runs, total_runs } = data
  // Oldest first, only runs that produced a score.
  const scored = runs.filter((r) => r.status === 'completed' && r.score !== null).reverse()
  const latest = scored[scored.length - 1]
  const sinceFirst = scored.length > 1 ? latest.score! - scored[0].score! : null

  return (
    <>
      <header className="page-head">
        <div>
          <h1>{repository.full_name}{repository.private && <span className="tag private">private</span>}</h1>
          <p>
            {repository.connected
              ? `Connected through ${repository.token_name ? `token “${repository.token_name}”` : 'public access'} · ${repository.source}`
              : 'No longer connected. Its history is kept.'}
            {' · '}
            <a href={repository.html_url} target="_blank" rel="noreferrer">Open on GitHub ↗</a>
          </p>
        </div>
        <div className="actions">
          {back}
          {canScan && repository.connected && (
            <button type="button" className="btn-primary small" disabled={starting || running} onClick={scan}>
              {running ? 'Scanning…' : 'Run new scan'}
            </button>
          )}
        </div>
      </header>
      {error && <div className="auth-error" role="alert">{error}</div>}

      <div className="stats">
        <div className="stat"><span>Total runs</span><b>{total_runs}</b></div>
        <div className="stat"><span>Latest score</span><b>{latest ? latest.score : '—'}</b></div>
        <div className="stat"><span>Best score</span><b>{scored.length ? Math.max(...scored.map((r) => r.score!)) : '—'}</b></div>
        <div className="stat">
          <span>Change since first scored run</span>
          <b className={sinceFirst !== null && sinceFirst < 0 ? 'bad' : ''}>{sinceFirst === null ? '—' : `${sinceFirst > 0 ? '+' : ''}${sinceFirst}`}</b>
        </div>
      </div>

      {scored.length > 1 && (
        <section className="panel">
          <h2>Health score over time <ScoreHelp /></h2>
          <ScoreTrend runs={scored} />
        </section>
      )}

      <section className="panel">
        <h2>Scan history</h2>
        {!runs.length ? (
          <p className="muted">This repository has not been scanned yet.</p>
        ) : (
          <table className="repos">
            <thead>
              <tr><th>Run</th><th>Score</th><th>Issues by severity</th><th>
                  Compared with previous{' '}
                  <Info label="new and fixed">
                    <b>New and fixed</b>
                    <span>New: an issue this run found that the previous scored run did not. Fixed: one it found then and not now. It can also be new because it was published since, even if your code did not change.</span>
                  </Info>
                </th><th>Commit</th><th><span className="sr-only">Report</span></th></tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.id}>
                  <td>
                    <strong>#{run.number}</strong>
                    <small>{new Date(run.created_at).toLocaleString()}</small>
                    <small>{[run.triggered_by && `by ${run.triggered_by}`, run.duration_seconds !== null && `${run.duration_seconds}s`].filter(Boolean).join(' · ')}</small>
                  </td>
                  <td data-label="Score">
                    <Score scan={run} />
                    <Change run={run} />
                    {run.status === 'failed' && <small className="bad">{run.error}</small>}
                  </td>
                  <td data-label="Issues by severity">
                    {run.status === 'completed' && run.score !== null ? (
                      <span className="severity-row">
                        {SEVERITIES.map((s) => (run.summary.severity?.[s] ? <span key={s} className={`pill sev-${s}`}>{run.summary.severity[s]} {s}</span> : null))}
                        {!SEVERITIES.some((s) => run.summary.severity?.[s]) && 'none'}
                      </span>
                    ) : '—'}
                  </td>
                  <td data-label="Compared with previous">
                    {run.previous ? (
                      <>
                        <span className={run.new_count ? 'bad' : ''}>{run.new_count} new</span> · <span className={run.fixed_count ? 'up' : ''}>{run.fixed_count} fixed</span>
                        <small>vs run #{run.previous.number}</small>
                      </>
                    ) : run.status === 'completed' && run.score !== null ? 'first result' : '—'}
                  </td>
                  <td data-label="Commit">
                    {run.commit_sha ? <a href={`${repository.html_url}/commit/${run.commit_sha}`} target="_blank" rel="noreferrer"><code>{run.commit_sha.slice(0, 7)}</code></a> : '—'}
                  </td>
                  <td>
                    <div className="actions end"><a className="btn-ghost" {...linkTo(`/deps/scans/${run.id}`)}>Report</a></div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {total_runs > runs.length && <p className="muted">Showing the latest {runs.length} of {total_runs} runs.</p>}
      </section>
    </>
  )
}
