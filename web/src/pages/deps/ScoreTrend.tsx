import { useState } from 'react'
import type { Run } from '../../api/deps'
import { navigate } from '../../router'

const W = 720
const H = 180
const PAD = { left: 30, right: 36, top: 14, bottom: 24 }

/** Health score of each scored run, oldest to newest. One series; the table below holds every value. */
export default function ScoreTrend({ runs }: { runs: Run[] }) {
  const [active, setActive] = useState<number | null>(null)
  const x = (i: number) => PAD.left + (i * (W - PAD.left - PAD.right)) / (runs.length - 1)
  const y = (score: number) => PAD.top + ((100 - score) * (H - PAD.top - PAD.bottom)) / 100
  const hit = (W - PAD.left - PAD.right) / (runs.length - 1)
  const shown = active === null ? null : runs[active]
  const last = runs[runs.length - 1]

  return (
    <div className="trend">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Health score over ${runs.length} runs, now ${last.score}`} onMouseLeave={() => setActive(null)}>
        {[0, 50, 100].map((v) => (
          <g key={v}>
            <line className="grid" x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} />
            <text x={PAD.left - 6} y={y(v) + 4} textAnchor="end">{v}</text>
          </g>
        ))}
        {shown && <line className="cross" x1={x(active!)} x2={x(active!)} y1={PAD.top} y2={H - PAD.bottom} />}
        <polyline points={runs.map((r, i) => `${x(i)},${y(r.score!)}`).join(' ')} />
        {runs.map((r, i) => (
          <g key={r.id}>
            {(runs.length <= 40 || i === active) && <circle cx={x(i)} cy={y(r.score!)} r={4} />}
            <rect x={x(i) - hit / 2} y={0} width={hit} height={H} onMouseEnter={() => setActive(i)} onClick={() => navigate(`/deps/scans/${r.id}`)} />
          </g>
        ))}
        <text className="end" x={x(runs.length - 1) + 8} y={y(last.score!) + 4}>{last.score}</text>
        <text x={x(0)} y={H - 6}>#{runs[0].number}</text>
        <text x={x(runs.length - 1)} y={H - 6} textAnchor="end">#{last.number}</text>
      </svg>
      {shown && (
        <div className="tip" style={{ left: `${(x(active!) / W) * 100}%` }}>
          <b>{shown.score}/100</b>
          <span>Run #{shown.number} · {new Date(shown.created_at).toLocaleString()}</span>
        </div>
      )}
    </div>
  )
}
