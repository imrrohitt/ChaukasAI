import type { Report } from '../../../api/deps'

const cell = (value: unknown) => String(value ?? '—').replaceAll('|', '\\|').replaceAll('\n', ' ')
const table = (head: string[], rows: unknown[][]) =>
  [head, head.map(() => '---'), ...rows].map((r) => `| ${r.map(cell).join(' | ')} |`).join('\n')

export function toMarkdown(report: Report) {
  const { summary } = report
  return [
    `# Dependency security report: ${report.repository}`,
    `Scanned ${report.finished_at} at commit ${report.commit_sha}. Health score **${report.score}/100**.`,
    summary.risk
      ? `Risk (lower is better): vulnerability ${summary.risk.vulnerability}, supply chain ${summary.risk.supply_chain}, dependency ${summary.risk.dependency}.`
      : '',
    '## Remediation',
    table(
      ['Package', 'Current', 'Recommended', 'Type', 'Notes'],
      report.remediation.map((r) => [r.package, r.current, r.recommended, r.relation, r.warnings.join(' ')]),
    ),
    '## Advisories',
    table(
      ['ID', 'Severity', 'CVSS', 'Package', 'Version', 'Summary'],
      report.findings
        .filter((f) => f.vuln_id)
        .map((f) => [f.vuln_id, f.severity, f.advisory?.cvss_score, f.package, f.version, f.advisory?.summary]),
    ),
    '## Dependency inventory',
    table(
      ['Package', 'Version', 'Latest', 'Type', 'Status', 'Licence'],
      report.packages.map((p) => [p.name, p.version, p.latest_version, p.relation, p.status, p.license]),
    ),
    '## Limits of this report',
    ...(summary.notes ?? []).map((n) => `- ${n}`),
  ].join('\n\n')
}
