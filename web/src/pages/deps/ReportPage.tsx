import { useEffect, useState } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type Report } from '../../api/deps'
import { useAuth } from '../../auth/AuthContext'
import { linkTo, navigate } from '../../router'
import { DataSources } from './glossary'
import { download, Section } from './report/common'
import DependencyGraph from './report/DependencyGraph'
import { toMarkdown } from './report/export'
import Inventory from './report/Inventory'
import Remediation from './report/Remediation'
import Summary from './report/Summary'
import SupplyChain from './report/SupplyChain'
import Vulnerabilities from './report/Vulnerabilities'
import './deps.css'
import './report/report.css'

const SECTIONS: [string, string][] = [
  ['summary', '01 Summary'],
  ['overview', '02 Severity'],
  ['inventory', '03 Inventory'],
  ['details', '04 Vulnerabilities'],
  ['graph', '05 Graph'],
  ['scorecard', '06 Scorecard'],
  ['remediation', '07 Remediation'],
  ['sources', 'Sources'],
]

export default function ReportPage({ scanId }: { scanId: number }) {
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState('')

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

  const { summary, score } = report
  const done = report.status === 'completed'
  const name = `${report.repository.replace('/', '-')}-run-${report.run_number ?? report.id}`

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
          {done && score !== null && (
            <>
              <button type="button" className="btn-ghost" onClick={() => download(`${name}.md`, toMarkdown(report), 'text/markdown')}>
                Download report
              </button>
              <button type="button" className="btn-ghost" onClick={() => download(`${name}.json`, JSON.stringify(report, null, 2), 'application/json')}>
                JSON
              </button>
              <button type="button" className="btn-ghost" onClick={() => window.print()}>Print</button>
            </>
          )}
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
          <p className="muted">Finding requirements.txt files, building the dependency tree and checking each package against:</p>
          <DataSources />
        </section>
      )}
      {report.status === 'failed' && <div className="auth-error" role="alert">{report.error}</div>}

      {done && score !== null && (
        <>
          {!report.detailed && (
            <p className="notice">
              This run is from before the detailed report, so it has no transitive packages, paths, Scorecard or remediation plan. Use <b>Scan again</b>.
            </p>
          )}
          <nav className="report-nav" aria-label="Report sections">
            {SECTIONS.map(([id, label]) => (
              <button type="button" key={id} onClick={() => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' })}>
                {label}
              </button>
            ))}
          </nav>
          {/* Keyed by run, so filters and generated files reset when another run is opened. */}
          <div key={report.id}>
            <Summary report={report} />
            <Vulnerabilities report={report}>
              <Inventory report={report} />
            </Vulnerabilities>
            <DependencyGraph report={report} />
            <SupplyChain report={report} />
            <Remediation report={report} canScan={canScan} onRescan={() => rescan(report.repository_id)} />
          </div>
        </>
      )}

      {done && !!summary.notes?.length && (
        <Section id="sources" number="i" title={score === null ? 'Result' : 'Data sources and limits'} hint="Live data fetched during this run, and what it does not cover.">
          {score !== null && <DataSources used={summary.sources} />}
          <ul>{summary.notes.map((note) => <li key={note}>{note}</li>)}</ul>
        </Section>
      )}
    </>
  )
}
