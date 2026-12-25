import type { Scan } from '../../api/deps'
import { linkTo } from '../../router'

export function scoreTone(score: number) {
  return score >= 80 ? 'good' : score >= 50 ? 'fair' : 'poor'
}

export function Score({ scan }: { scan: Scan }) {
  if (scan.status === 'failed') return <span className="pill poor">Failed</span>
  if (scan.status !== 'completed') return <span className="pill">Scanning…</span>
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
