import type { ReactNode } from 'react'
import type { PackageStatus, Severity } from '../../../api/deps'

export const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low']

export const STATUS_LABEL: Record<PackageStatus, string> = {
  malicious: 'Malicious',
  vulnerable: 'Vulnerable',
  outdated: 'Outdated',
  secure: 'No known flaws',
  unchecked: 'Not checked',
}

const STATUS_TONE: Record<PackageStatus, string> = {
  malicious: 'poor',
  vulnerable: 'poor',
  outdated: 'fair',
  secure: 'good',
  unchecked: '',
}

export function Status({ value }: { value?: PackageStatus }) {
  if (!value) return <span className="pill">Scan again</span>
  return <span className={`pill ${STATUS_TONE[value]}`}>{STATUS_LABEL[value]}</span>
}

export function SeverityPill({ value }: { value: Severity }) {
  return <span className={`pill sev-${value}`}>{value}</span>
}

export const osvUrl = (id: string) => `https://osv.dev/vulnerability/${encodeURIComponent(id)}`
export const pypiUrl = (name: string, version?: string | null) =>
  `https://pypi.org/project/${encodeURIComponent(name)}/${version ? `${encodeURIComponent(version)}/` : ''}`

export const day = (value?: string | null) => (value ? new Date(value).toLocaleDateString() : '—')

export function Section({ id, number, title, hint, children }: { id: string; number: string; title: string; hint: string; children: ReactNode }) {
  return (
    <section className="panel report-section" id={id} aria-labelledby={`${id}-title`}>
      <header>
        <b>{number}</b>
        <div>
          <h2 id={`${id}-title`}>{title}</h2>
          <p className="muted">{hint}</p>
        </div>
      </header>
      {children}
    </section>
  )
}

export function download(name: string, content: string, type = 'text/plain') {
  const url = URL.createObjectURL(new Blob([content], { type }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  URL.revokeObjectURL(url)
}

export function Chain({ path }: { path: string[] }) {
  return (
    <ol className="chain">
      <li>Your application</li>
      {path.map((name) => (
        <li key={name}>{name}</li>
      ))}
    </ol>
  )
}
