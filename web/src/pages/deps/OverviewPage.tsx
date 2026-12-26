import { useState } from 'react'
import type { Severity } from '../../api/deps'
import { linkTo, navigate } from '../../router'
import AddSource from './AddSource'
import { PageHead, useDeps } from './common'
import { DataSources, ScoreHelp } from './glossary'
import { ago, Score } from './shared'

const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low']

export default function OverviewPage() {
  const { data, error, reload, can } = useDeps()
  const [adding, setAdding] = useState(false)

  if (!data) {
    return (
      <>
        <PageHead title="Chaukas Deps" text="Dependency security for your company’s Python repositories." />
        {error ? <div className="auth-error" role="alert">{error}</div> : <p className="muted">Loading…</p>}
      </>
    )
  }

  const { tokens, sources, repositories } = data
  const done = repositories.flatMap((r) => (r.latest_scan?.status === 'completed' && r.latest_scan.score !== null ? [{ repo: r, scan: r.latest_scan }] : []))
  const average = done.length ? Math.round(done.reduce((n, d) => n + d.scan.score!, 0) / done.length) : null
  const severity = SEVERITIES.map((s) => [s, done.reduce((n, d) => n + (d.scan.summary.severity?.[s] ?? 0), 0)] as const)
  const most = Math.max(1, ...severity.map(([, n]) => n))
  const worst = [...done].sort((a, b) => a.scan.score! - b.scan.score!).slice(0, 5)
  const recent = repositories.filter((r) => r.latest_scan).sort((a, b) => b.latest_scan!.id - a.latest_scan!.id).slice(0, 6)
  const broken = [
    ...tokens.filter((t) => t.status === 'invalid').map((t) => ({ to: '/deps/tokens', text: `Token “${t.name}” no longer works.` })),
    ...sources.filter((s) => s.sync_status === 'failed').map((s) => ({ to: '/deps/github', text: `${s.target}: ${s.sync_error}` })),
  ]
  const steps = [
    { done: tokens.length > 0, to: '/deps/tokens', title: 'Add a token', text: 'Needed for private repositories.' },
    { done: sources.length > 0, to: '/deps/github', title: 'Connect GitHub', text: 'An organization, user or repository.' },
    { done: repositories.some((r) => r.latest_scan), to: '/deps/repositories', title: 'Run a scan', text: 'Get the health score and fixes.' },
  ]

  return (
    <>
      <PageHead title="Chaukas Deps" text="Dependency security for your company’s Python repositories." worker={data.worker}>
        {can('manage') && <button type="button" className="btn-primary small" onClick={() => setAdding(true)}>+ Add from GitHub</button>}
      </PageHead>
      {error && <div className="auth-error" role="alert">{error}</div>}
      {broken.map((b) => <div key={b.text} className="auth-error" role="alert">{b.text} <a {...linkTo(b.to)}>Fix it</a></div>)}

      {!steps.every((s) => s.done) && (
        <ol className="checklist">
          {steps.map((s, i) => (
            <li key={s.title} className={s.done ? 'done' : ''}>
              <a {...linkTo(s.to)}><b>{s.done ? '✓' : i + 1}</b><span><strong>{s.title}</strong><small>{s.text}</small></span></a>
            </li>
          ))}
        </ol>
      )}

      <div className="stats">
        <a className="stat" {...linkTo('/deps/tokens')}><span>Tokens</span><b>{tokens.length}</b></a>
        <a className="stat" {...linkTo('/deps/github')}><span>GitHub entries</span><b>{sources.length}</b></a>
        <a className="stat" {...linkTo('/deps/repositories')}><span>Repositories</span><b>{repositories.length}</b></a>
        <div className="stat"><span>Scanned with a score</span><b>{done.length}</b></div>
        <div className="stat"><span>Average health score <ScoreHelp /></span><b>{average ?? '—'}</b></div>
      </div>

      <div className="grid-2">
        <section className="panel">
          <h2>Findings by severity</h2>
          {done.length ? (
            <ul className="bars">
              {severity.map(([name, count]) => (
                <li key={name}>
                  <span>{name}</span>
                  <i><em className={`sev-bar-${name}`} style={{ width: `${(count / most) * 100}%` }} /></i>
                  <b>{count}</b>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Appears after the first scan.</p>
          )}
        </section>
        <section className="panel">
          <h2>Needs attention first</h2>
          {worst.length ? (
            <ul className="rows">
              {worst.map(({ repo, scan }) => (
                <li key={repo.id}>
                  <div><strong>{repo.full_name}</strong><small>scanned {ago(scan.finished_at)}</small></div>
                  <Score scan={scan} />
                  <a className="btn-ghost" {...linkTo(`/deps/scans/${scan.id}`)}>Report</a>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Lowest scores will be listed here.</p>
          )}
        </section>
        <section className="panel">
          <h2>Latest scans</h2>
          {recent.length ? (
            <ul className="rows">
              {recent.map((repo) => (
                <li key={repo.id}>
                  <div><strong>{repo.full_name}</strong><small>{repo.scan_count} run{repo.scan_count === 1 ? '' : 's'} · {new Date(repo.latest_scan!.created_at).toLocaleString()}</small></div>
                  <Score scan={repo.latest_scan!} />
                  <a className="btn-ghost" {...linkTo(`/deps/repos/${repo.id}`)}>History</a>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No scan has run yet.</p>
          )}
        </section>
        <section className="panel">
          <h2>What scans are checked against</h2>
          <p className="muted">Only package names and versions are looked up. Your code is never run.</p>
          <DataSources />
        </section>
      </div>

      {adding && (
        <AddSource tokens={tokens} sources={sources} onChanged={reload} onClose={() => setAdding(false)} onView={() => navigate('/deps/repositories')} />
      )}
    </>
  )
}
