import { useState } from 'react'
import type { Package, Report } from '../../../api/deps'
import { Section, Status } from './common'

const isBad = (p?: Package) => p?.status === 'vulnerable' || p?.status === 'malicious'

export default function DependencyGraph({ report }: { report: Report }) {
  const packages = new Map(report.packages.map((p) => [p.name, p]))
  const children = new Map<string, string[]>()
  for (const edge of report.edges) children.set(edge.from, [...(children.get(edge.from) ?? []), edge.to])
  const bad = report.packages.filter(isBad)
  const [onlyBad, setOnlyBad] = useState(bad.length > 0 && report.packages.length > 30)

  // Names that are vulnerable or lead to a vulnerable package.
  const leads = new Set(bad.map((p) => p.name))
  for (let grew = true; grew; ) {
    grew = false
    for (const e of report.edges)
      if (leads.has(e.to) && !leads.has(e.from)) {
        leads.add(e.from)
        grew = true
      }
  }

  // Each package is expanded once; later appearances point back to it.
  const seen = new Set<string>()
  function node(name: string, trail: string[]) {
    const pkg = packages.get(name)
    const kids = (children.get(name) ?? []).filter((c) => !trail.includes(c) && (!onlyBad || leads.has(c)))
    const repeated = seen.has(name) && kids.length > 0
    seen.add(name)
    const label = (
      <span className={isBad(pkg) ? 'node bad-node' : leads.has(name) ? 'node leads' : 'node'}>
        <b>{name}</b> {pkg?.version} <Status value={pkg?.status} />
        {repeated && <small> · shown above</small>}
      </span>
    )
    return (
      <li key={name}>
        {kids.length && !repeated ? (
          <details open={trail.length < 2 || leads.has(name)}>
            <summary>{label}</summary>
            <ul>{kids.map((kid) => node(kid, [...trail, name]))}</ul>
          </details>
        ) : (
          label
        )}
      </li>
    )
  }

  const files = report.summary.files ?? []
  return (
    <Section id="graph" number="05" title="Dependency graph" hint="Which package brings in which. Red is vulnerable; amber leads to a vulnerable one.">
      {bad.length > 0 && (
        <label className="check no-print">
          <input type="checkbox" checked={onlyBad} onChange={(e) => setOnlyBad(e.target.checked)} /> Show only chains that reach a vulnerable package
        </label>
      )}
      <ul className="tree">
        <li>
          <span className="node">
            <b>Your application</b> {report.repository}
          </span>
          <ul>
            {files.map((file) => {
              seen.clear()
              const roots = report.packages.filter(
                (p) => p.relation === 'direct' && p.file_path === file && (!onlyBad || leads.has(p.name)),
              )
              return (
                <li key={file}>
                  <span className="node">
                    <b>{file}</b>
                  </span>
                  <ul>{roots.map((p) => node(p.name, []))}</ul>
                </li>
              )
            })}
          </ul>
        </li>
      </ul>
    </Section>
  )
}
