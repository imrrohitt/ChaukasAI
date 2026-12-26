import type { Scan } from '../../api/deps'
import { linkTo } from '../../router'

export function scoreTone(score: number) {
  return score >= 80 ? 'good' : score >= 50 ? 'fair' : 'poor'
}

export const isScanning = (scan: Scan | null) => scan?.status === 'queued' || scan?.status === 'running'

export function ago(value: string | null) {
  if (!value) return 'never'
  const seconds = Math.max(0, (Date.now() - new Date(value).getTime()) / 1000)
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`
  return new Date(value).toLocaleDateString()
}

export function Spinner() {
  return <span className="spinner" aria-hidden="true" />
}

export function Score({ scan }: { scan: Scan }) {
  if (scan.status === 'failed') return <span className="pill poor">Failed</span>
  if (scan.status === 'queued') return <span className="pill info"><Spinner />Queued</span>
  if (scan.status === 'running') return <span className="pill info"><Spinner />Scanning</span>
  if (scan.score === null) return <span className="pill">No requirements.txt</span>
  return <span className={`pill ${scoreTone(scan.score)}`}>{scan.score}/100</span>
}

export function ScanTable({ scans }: { scans: Scan[] }) {
  if (!scans.length) return <p className="muted">No scans yet.</p>
  return (
    <ul className="rows">
      {scans.map((scan) => (
        <li key={scan.id}>
          <div>
            <strong>{scan.repository}</strong>
            <small>{new Date(scan.created_at).toLocaleString()}</small>
          </div>
          <Score scan={scan} />
          <a className="btn-ghost" {...linkTo(`/deps/scans/${scan.id}`)}>
            View report
          </a>
        </li>
      ))}
    </ul>
  )
}
