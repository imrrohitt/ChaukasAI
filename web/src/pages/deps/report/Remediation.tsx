import { useState } from 'react'
import { errorMessage } from '../../../api/client'
import { depsApi, type FixedFile, type Report } from '../../../api/deps'
import { download, Section, SeverityPill } from './common'

export default function Remediation({ report, canScan, onRescan }: { report: Report; canScan: boolean; onRescan: () => void }) {
  const [fixed, setFixed] = useState<FixedFile | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const plan = report.remediation
  const files = [...new Set(plan.filter((i) => i.recommended).map((i) => i.file_path))]

  async function generate(file: string) {
    setBusy(file)
    setError('')
    try {
      setFixed(await depsApi.fixedRequirements(report.id, file))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy('')
    }
  }

  const before = new Set(fixed?.original.split('\n'))

  return (
    <Section id="remediation" number="07" title="Remediation center" hint="What to change, what could break, and a ready requirements file.">
      {!plan.length && <p className="muted">No upgrades are needed for known flaws.</p>}
      {!!plan.length && (
        <div className="table-wrap">
          <table className="repos">
            <thead>
              <tr>
                <th>Package</th>
                <th>Current</th>
                <th>Recommended</th>
                <th>Change</th>
                <th>Notes</th>
              </tr>
            </thead>
            <tbody>
              {plan.map((item) => (
                <tr key={`${item.package}:${item.file_path}:${item.current}`}>
                  <td>
                    <strong>{item.package}</strong> {item.severity && <SeverityPill value={item.severity} />}
                    <small>
                      {item.relation}
                      {item.via.length > 0 && ` · via ${[...new Set(item.via)].join(', ')}`}
                    </small>
                  </td>
                  <td>{item.current}</td>
                  <td className={item.recommended ? 'up' : 'bad'}>{item.recommended ?? 'No fixed release'}</td>
                  <td>{item.change ? <span className={`pill ${item.change === 'major' ? 'poor' : item.change === 'minor' ? 'fair' : 'good'}`}>{item.change}</span> : '—'}</td>
                  <td>
                    {item.warnings.map((w) => (
                      <small key={w}>{w}</small>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="actions no-print">
        {canScan &&
          files.map((file) => (
            <button type="button" key={file} className="btn-primary small" disabled={!!busy} onClick={() => generate(file)}>
              {busy === file ? 'Generating…' : `Generate updated ${file}`}
            </button>
          ))}
        {canScan && (
          <button type="button" className="btn-ghost" onClick={onRescan}>
            Rescan after remediation
          </button>
        )}
      </div>
      {error && <div className="auth-error" role="alert">{error}</div>}

      {fixed && (
        <div className="fixed">
          <div className="panel-head">
            <h3>
              {fixed.path} at {fixed.commit_sha.slice(0, 7)} · {fixed.changes.length} change{fixed.changes.length === 1 ? '' : 's'}
            </h3>
            <button type="button" className="btn-ghost no-print" onClick={() => download(fixed.path.split('/').pop()!, fixed.content)}>
              Download fixed file
            </button>
          </div>
          {[...fixed.warnings, ...fixed.skipped].map((w) => (
            <p className="warning" key={w}>{w}</p>
          ))}
          <ul>
            {fixed.changes.map((c) => (
              <li key={c.package}>
                <b>{c.package}</b> {c.from} → {c.to}
                {c.line ? ` (line ${c.line})` : ' (new pin)'}
              </li>
            ))}
          </ul>
          <pre className="file">
            {fixed.content.split('\n').map((line, i) => (
              <span key={i} className={line && !before.has(line) ? 'changed' : undefined}>
                {line}
                {'\n'}
              </span>
            ))}
          </pre>
          <p className="muted">Nothing was changed in your repository. Review the file, commit it, then scan again.</p>
        </div>
      )}
    </Section>
  )
}
