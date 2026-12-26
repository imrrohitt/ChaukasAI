import type { Report } from '../../../api/deps'
import { linkTo } from '../../../router'
import { ScoreHelp } from '../glossary'
import { scoreTone } from '../shared'
import { Section, SEVERITIES } from './common'

const level = (risk: number) => (risk >= 75 ? 'Critical' : risk >= 50 ? 'High' : risk >= 25 ? 'Moderate' : 'Low')

/** Keep the wording in step with app/services/deps/risk.py. */
const DIMENSIONS = [
  {
    key: 'vulnerability' as const,
    name: 'Vulnerability risk',
    how: 'The worst advisory of each vulnerable package (critical 40, high 25, medium 10, low 4, plus 20 if actively exploited), added up to at most 100. A malicious package makes it 100.',
  },
  {
    key: 'supply_chain' as const,
    name: 'Supply chain risk',
    how: 'Average over all packages of: (10 − OpenSSF score) × 6, or 30 if unknown; plus 30 if deprecated, 30 if yanked, 25 if nothing was released for two years.',
  },
  {
    key: 'dependency' as const,
    name: 'Dependency risk',
    how: 'How hard the vulnerable packages are to fix: 30 each, plus 20 if transitive, 5 per extra path (up to 20), 20 for a major upgrade, 30 if no fix or a constraint conflict. Averaged.',
  },
]

export default function Summary({ report }: { report: Report }) {
  const { summary, findings, previous, fixed, score, remediation } = report
  const counts = summary.status_counts
  const advisories = findings.filter((f) => f.vuln_id)
  const worst = Math.max(1, ...SEVERITIES.map((s) => advisories.filter((f) => f.severity === s).length))
  const bad = (counts?.vulnerable ?? 0) + (counts?.malicious ?? 0)
  const added = findings.filter((f) => f.is_new).length
  const total = summary.package_count ?? 0
  const tiles: [string, number | string, string][] = [
    ['Total packages', total, summary.direct_count !== undefined ? `${summary.direct_count} direct · ${total - summary.direct_count} transitive` : ''],
    ['Vulnerable', counts ? bad : '—', counts?.malicious ? `${counts.malicious} malicious` : 'with a known flaw'],
    ['Outdated', counts?.outdated ?? '—', 'newer minor or major exists'],
    ['No known flaws', counts?.secure ?? '—', counts?.unchecked ? `${counts.unchecked} not checked` : 'and current'],
  ]

  return (
    <Section id="summary" number="01" title="Executive summary" hint="Overall security posture and what to do first.">
      <div className="verdict">
        <div className={`score ${scoreTone(score!)}`}>
          <b>{score}</b>
          <span>health score</span>
        </div>
        <div>
          <h3 className={bad ? 'bad' : 'up'}>{bad ? `Risk detected in ${bad} package${bad > 1 ? 's' : ''}` : 'No known vulnerable packages'}</h3>
          <p className="muted">
            {summary.files?.join(', ')} · scan completed {new Date(report.finished_at!).toLocaleString()} <ScoreHelp />
          </p>
          <p className="muted">
            Points lost:{' '}
            {Object.entries(summary.deductions ?? {})
              .filter(([, points]) => points > 0)
              .map(([name, points]) => `${name} −${points}`)
              .join(', ') || 'none'}
          </p>
        </div>
      </div>

      <div className="stats">
        {tiles.map(([label, value, note]) => (
          <div className="stat" key={label}>
            <span>{label}</span>
            <b className={label === 'Vulnerable' && bad ? 'bad' : ''}>{value}</b>
            <span>{note}</span>
          </div>
        ))}
      </div>

      <div className="grid-2">
        <div>
          <h3>Vulnerability severity</h3>
          <ul className="bars">
            {SEVERITIES.map((severity) => {
              const count = advisories.filter((f) => f.severity === severity).length
              return (
                <li key={severity}>
                  <span>{severity}</span>
                  <i>
                    <em className={`sev-bar-${severity}`} style={{ width: `${(100 * count) / worst}%` }} />
                  </i>
                  <b>{count}</b>
                </li>
              )
            })}
          </ul>
        </div>
        <div>
          <h3>Fix first</h3>
          {!remediation.length && <p className="muted">Nothing needs an upgrade for a known flaw.</p>}
          <ol className="first">
            {remediation.slice(0, 3).map((item) => (
              <li key={`${item.package}:${item.file_path}`}>
                <strong>{item.package}</strong> {item.current} → {item.recommended ?? 'no fixed release'}
                <small>
                  {item.exploited && <span className="bad">actively exploited · </span>}
                  {item.severity} · {item.fixes_count} flaw{item.fixes_count === 1 ? '' : 's'} · {item.relation}
                </small>
              </li>
            ))}
          </ol>
        </div>
      </div>

      {summary.risk && (
        <>
          <h3>Risk dimensions (0 to 100, lower is better)</h3>
          <div className="risks">
            {DIMENSIONS.map(({ key, name, how }) => {
              const value = summary.risk![key]
              return (
                <div key={key}>
                  <span>{name}</span>
                  <b>
                    {value} <small>{level(value)}</small>
                  </b>
                  <i>
                    <em className={`risk-${level(value).toLowerCase()}`} style={{ width: `${value}%` }} />
                  </i>
                  <details>
                    <summary>How it is calculated</summary>
                    <p>{how}</p>
                  </details>
                </div>
              )
            })}
          </div>
        </>
      )}

      {previous && (
        <p className="notice">
          Since run #{previous.number}: score {previous.score} → {score}, <b>{added}</b> new and <b>{fixed.length}</b> fixed.{' '}
          <a {...linkTo(`/deps/scans/${previous.id}`)}>Open run #{previous.number}</a>
          {fixed.length > 0 && <span> · Fixed: {[...new Set(fixed.map((f) => f.package ?? f.title))].join(', ')}</span>}
        </p>
      )}
    </Section>
  )
}
