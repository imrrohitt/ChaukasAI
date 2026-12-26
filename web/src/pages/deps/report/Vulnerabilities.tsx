import { useState } from 'react'
import type { Finding, Report, Severity } from '../../../api/deps'
import Info from '../Info'
import { CveHelp } from '../glossary'
import { Chain, day, osvUrl, Section, SeverityPill, SEVERITIES } from './common'

/** One card per vulnerable package: one upgrade usually clears all of its advisories. */
function byPackage(findings: Finding[]) {
  const groups = new Map<string, Finding[]>()
  for (const f of findings.filter((item) => item.vuln_id)) {
    const key = `${f.package}@${f.version}`
    const list = groups.get(key) ?? []
    // The same package in two files has the same advisories; show each once.
    if (!list.some((item) => item.vuln_id === f.vuln_id)) groups.set(key, [...list, f])
  }
  return [...groups.values()]
}

function Advisory({ f }: { f: Finding }) {
  const a = f.advisory
  const rows: [string, React.ReactNode][] = [
    ['Installed version', f.version ?? 'not fixed'],
    ['Fixed in', a?.fixes.length ? a.fixes.join(', ') : 'no fixed release listed'],
    ['Affected versions', a?.affected_ranges.join(' | ') || '—'],
    [
      'CVSS score',
      a?.cvss_score != null ? (
        <>
          <b>{a.cvss_score.toFixed(1)}</b> <small>{a.cvss_vector}</small>
        </>
      ) : (
        'not published'
      ),
    ],
    ['EPSS (next 30 days)', f.epss != null ? `${(f.epss * 100).toFixed(1)}%` : '—'],
    ['Exploited now', f.kev ? 'Yes, on the CISA KEV list' : 'Not on the CISA KEV list'],
    ['Also known as', a?.aliases.join(', ') || '—'],
    ['Weakness', a?.cwes.join(', ') || '—'],
    ['Published', day(a?.published)],
    ['Source', 'OSV.dev'],
  ]
  return (
    <article className="advisory">
      <h4>
        <SeverityPill value={f.severity} />{' '}
        <a href={osvUrl(f.vuln_id!)} target="_blank" rel="noreferrer">
          {f.vuln_id}
        </a>
        {f.kev && <span className="pill poor">Actively exploited</span>}
        {f.is_new && <span className="pill info">New</span>}
      </h4>
      <p>{a?.summary ?? f.explanation}</p>
      <table className="facts">
        <tbody>
          {rows.map(([label, value]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {a?.details && (
        <details>
          <summary>Why is this vulnerable?</summary>
          <pre className="advisory-text">{a.details}</pre>
        </details>
      )}
      {!!a?.references.length && (
        <details>
          <summary>References ({a.references.length})</summary>
          <ul>
            {a.references.map((url) => (
              <li key={url}>
                <a href={url} target="_blank" rel="noreferrer">
                  {url}
                </a>
              </li>
            ))}
          </ul>
        </details>
      )}
    </article>
  )
}

/** Sections 02 and 04 share the severity filter; `children` (the inventory, 03) sits between them. */
export default function Vulnerabilities({ report, children }: { report: Report; children: React.ReactNode }) {
  const [severity, setSeverity] = useState<Severity | null>(null)
  const all = byPackage(report.findings)
  const groups = severity ? all.filter((g) => g.some((f) => f.severity === severity)) : all
  const [first] = all
  const count = (value: Severity) => all.reduce((n, g) => n + g.filter((f) => f.severity === value).length, 0)

  return (
    <>
      <Section id="overview" number="02" title="Vulnerability overview" hint="Known advisories by severity. Select one to filter the details below.">
        <div className="stats">
          {SEVERITIES.map((value) => (
            <button
              type="button"
              key={value}
              className={severity === value ? 'stat selected' : 'stat'}
              aria-pressed={severity === value}
              onClick={() => setSeverity(severity === value ? null : value)}
            >
              <span className="capital">{value}</span>
              <b>{count(value)}</b>
            </button>
          ))}
        </div>
      </Section>

      {children}

      <Section id="details" number="04" title="Vulnerability details" hint="Affected versions, scores, how each package reaches your application, and the fix.">
        <span className="muted">What the IDs and scores mean: CVE</span>
        <CveHelp />
        <span className="muted"> · CVSS</span>
        <Info label="CVSS">
          <b>CVSS, 0 to 10</b>
          <span>How severe a flaw is in general. 9 or more is critical, 7 high, 4 medium.</span>
        </Info>
        {!groups.length && <p className="muted">No known advisories{severity ? ` of ${severity} severity` : ''}.</p>}
        {groups.map((group) => {
          const [f] = group
          const worst = SEVERITIES.find((value) => group.some((item) => item.severity === value)) ?? f.severity
          const pkg = report.packages.find((p) => p.name === f.package && p.version === f.version)
          const plan = report.remediation.find((r) => r.package === f.package && r.current === f.version)
          return (
            <details className="vuln" key={`${f.package}@${f.version}`} open={group === first || undefined}>
              <summary>
                <SeverityPill value={worst} />
                <strong>
                  {f.package} {f.version}
                </strong>
                <span>
                  {group.length} advisor{group.length === 1 ? 'y' : 'ies'}
                </span>
                {pkg && <span className={`tag ${pkg.relation}`}>{pkg.relation === 'direct' ? 'Direct' : 'Transitive'}</span>}
                {group.some((item) => item.kev) && <span className="pill poor">Actively exploited</span>}
                {f.layer === 'malware' && <span className="pill poor">Malicious</span>}
              </summary>
              <div className="vuln-body">
                <div className="grid-2">
                  <div>
                    <h3>Affected dependency path</h3>
                    {pkg?.paths?.length ? pkg.paths.map((path) => <Chain key={path.join('>')} path={path} />) : <p className="muted">Not recorded.</p>}
                  </div>
                  <div>
                    <h3>Recommended fix</h3>
                    <p className="fix">{plan?.recommended ? `Upgrade ${f.package} to ${plan.recommended}.` : f.fix}</p>
                    <ul>{plan?.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
                  </div>
                </div>
                {group.map((item) => (
                  <Advisory key={item.id} f={item} />
                ))}
              </div>
            </details>
          )
        })}
      </Section>
    </>
  )
}
