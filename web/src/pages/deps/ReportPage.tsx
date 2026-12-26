import { useEffect, useState } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type Finding, type Layer, type Report } from '../../api/deps'
import { useAuth } from '../../auth/AuthContext'
import { linkTo, navigate } from '../../router'
import { CveHelp, DataSources, LAYER_HELP, ScoreHelp } from './glossary'
import Info from './Info'
import { scoreTone } from './shared'
import './deps.css'

const LAYERS: [Layer, string][] = [
  ['malware', 'Malware'],
  ['vulnerability', 'Vulnerability'],
  ['pin', 'Version pin'],
  ['hash', 'Hash verify'],
  ['cooldown', 'Cooldown'],
]

/** One card per vulnerable package (one upgrade fixes its flaws); other findings stay single. */
function groupFindings(findings: Finding[]) {
  const groups = new Map<string, Finding[]>()
  for (const f of findings) {
    const key = f.layer === 'vulnerability' ? `${f.file_path}:${f.line}:${f.package}` : String(f.id)
    groups.set(key, [...(groups.get(key) ?? []), f])
  }
  return [...groups.values()]
}

function Meta({ f }: { f: Finding }) {
  return (
    <small>
      {f.file_path}
      {f.line && `:${f.line}`}
      {f.vuln_id && (
        <>
          {' · '}
          <a href={`https://osv.dev/vulnerability/${encodeURIComponent(f.vuln_id)}`} target="_blank" rel="noreferrer">
            {f.vuln_id}
          </a>
        </>
      )}
      {f.epss !== null && (
        <>
          {` · EPSS ${(f.epss * 100).toFixed(1)}%`}
          <Info label="EPSS">
            <b>EPSS {(f.epss * 100).toFixed(1)}%</b>
            <span>The estimated chance that this flaw is exploited somewhere in the next 30 days.</span>
          </Info>
        </>
      )}
      {f.kev && ' · actively exploited (on the CISA KEV list)'}
    </small>
  )
}

export default function ReportPage({ scanId }: { scanId: number }) {
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState('')
  const [layer, setLayer] = useState<Layer | null>(null)

  const { user } = useAuth()
  const canScan = !!user?.full_access || !!user?.permissions?.includes('deps:scan')
  const [starting, setStarting] = useState(false)
  const [rescanError, setRescanError] = useState('')

  async function rescan(repository: number) {
    setStarting(true)
    setRescanError('')
    try {
      const started = await depsApi.startScan(repository)
      navigate(`/deps/scans/${started.id}`)
    } catch (e) {
      setRescanError(errorMessage(e))
      setStarting(false)
    }
  }

  useEffect(() => {
    let timer: number | undefined
    let stopped = false
    async function load() {
      try {
        const data = await depsApi.report(scanId)
        if (stopped) return
        setReport(data)
        if (data.status === 'queued' || data.status === 'running') timer = window.setTimeout(load, 2000)
      } catch (e) {
        if (!stopped) setError(errorMessage(e))
      }
    }
    void load()
    return () => {
      stopped = true
      window.clearTimeout(timer)
    }
  }, [scanId])

  const home = <a className="btn-ghost" {...linkTo('/deps/repositories')}>← Repositories</a>
  if (error) return <>{home}<div className="auth-error" role="alert">{error}</div></>
  if (!report) return <p className="muted">Loading…</p>

  const { summary, findings, score, fixed, previous } = report
  const added = findings.filter((f) => f.is_new).length
  const done = report.status === 'completed'
  const shown = layer ? findings.filter((f) => f.layer === layer) : findings

  return (
    <>
      <header className="page-head">
        <div>
          <h1>{report.repository}</h1>
          <p>
            {report.run_number && `Run #${report.run_number} · `}
            {new Date(report.created_at).toLocaleString()}
            {report.commit_sha && ` · commit ${report.commit_sha.slice(0, 7)}`}
          </p>
        </div>
        <div className="actions">
          {home}
          <a className="btn-ghost" {...linkTo(`/deps/repos/${report.repository_id}`)}>Scan history</a>
          {canScan && (done || report.status === 'failed') && (
            <button type="button" className="btn-primary small" disabled={starting} onClick={() => rescan(report.repository_id)}>
              {starting ? 'Starting…' : 'Scan again'}
            </button>
          )}
        </div>
      </header>
      {rescanError && <div className="auth-error" role="alert">{rescanError}</div>}

      {(report.status === 'queued' || report.status === 'running') && (
        <section className="panel" role="status">
          <h2>Scanning…</h2>
          <p className="muted">Finding requirements.txt files and checking each package against:</p>
          <DataSources />
        </section>
      )}
      {report.status === 'failed' && <div className="auth-error" role="alert">{report.error}</div>}

      {done && score !== null && (
        <>
          <section className="panel score-panel">
            <div className={`score ${scoreTone(score)}`}>
              <b>{score}</b>
              <span>health score</span>
            </div>
            <div>
              <p>
                <strong>{summary.package_count}</strong> packages in {summary.files?.join(', ')} <ScoreHelp />
              </p>
              <p className="muted">
                Points lost:{' '}
                {Object.entries(summary.deductions ?? {})
                  .filter(([, points]) => points > 0)
                  .map(([name, points]) => `${name} −${points}`)
                  .join(', ') || 'none'}
              </p>
            </div>
          </section>

          {previous && (
            <section className="panel">
              <h2>
                Since run #{previous.number}: score {previous.score} → {score}
              </h2>
              <p className="muted">
                <b>{added}</b> new · <b>{fixed.length}</b> fixed ·{' '}
                <a {...linkTo(`/deps/scans/${previous.id}`)}>open run #{previous.number}</a>
              </p>
              {fixed.length > 0 && (
                <details>
                  <summary>Show what was fixed</summary>
                  <ul>
                    {fixed.map((f) => (
                      <li key={`${f.title}:${f.vuln_id}`}>
                        {f.title} {f.vuln_id && `(${f.vuln_id})`}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </section>
          )}

          <section className="panel">
            <h2>Checked against</h2>
            {summary.sources ? (
              <p className="muted">Live data fetched during this run, on {new Date(report.finished_at!).toLocaleString()}.</p>
            ) : (
              <p className="muted">This run is from before the details were recorded. Scan again to see what each source returned.</p>
            )}
            <DataSources used={summary.sources} />
          </section>

          <div className="stats layers">
            {LAYERS.map(([key, label]) => (
              <div key={key} className="layer">
                <button
                  type="button"
                  className={layer === key ? 'stat selected' : 'stat'}
                  aria-pressed={layer === key}
                  onClick={() => setLayer(layer === key ? null : key)}
                >
                  <span>{label}</span>
                  <b>{summary.layers?.[key] ?? 0}</b>
                </button>
                <Info label={label}>
                  <b>{label}</b>
                  <span>{LAYER_HELP[key]}</span>
                </Info>
              </div>
            ))}
          </div>

          <section className="panel">
            <h2>
              Fix these first <CveHelp />
            </h2>
            {!shown.length && <p className="muted">Nothing found in this layer.</p>}
            <ol className="findings">
              {groupFindings(shown).map((group) => {
                // Findings arrive in priority order, so the first one is the worst.
                const [f] = group
                const many = group.length > 1
                // Flaws with no fixed release carry a different sentence; show the upgrade one.
                const fix = (group.find((g) => g.fix.startsWith('Upgrade')) ?? f).fix
                return (
                  <li key={f.id}>
                    <div className="finding-head">
                      <span className={`pill sev-${f.severity}`}>{f.severity}</span>
                      <strong>{many ? `${f.package} ${f.version} has ${group.length} known vulnerabilities` : f.title}</strong>
                      {group.some((g) => g.is_new) && <span className="pill info">New</span>}
                    </div>
                    {!many && <p>{f.explanation}</p>}
                    <p className="fix"><b>Fix:</b> {fix}</p>
                    {!many ? (
                      <Meta f={f} />
                    ) : (
                      <details>
                        <summary>Why? See all {group.length}</summary>
                        <ul>
                          {group.map((item) => (
                            <li key={item.id}>
                              <span className={`pill sev-${item.severity}`}>{item.severity}</span> {item.explanation}
                              {item.fix.startsWith('No fixed release') && ' No fixed release is listed for this one.'}
                              <Meta f={item} />
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}
                  </li>
                )
              })}
            </ol>
          </section>
        </>
      )}

      {done && !!summary.notes?.length && (
        <section className="panel">
          <h2>{score === null ? 'Result' : 'What this report does not cover'}</h2>
          <ul>{summary.notes.map((note) => <li key={note}>{note}</li>)}</ul>
        </section>
      )}
    </>
  )
}
