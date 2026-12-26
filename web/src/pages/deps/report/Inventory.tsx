import { Fragment, useState } from 'react'
import type { Package, Report } from '../../../api/deps'
import { Chain, day, pypiUrl, Section, SeverityPill, Status } from './common'

const FILTERS: [string, string, (p: Package) => boolean][] = [
  ['all', 'All', () => true],
  ['direct', 'Direct', (p) => p.relation === 'direct'],
  ['transitive', 'Transitive', (p) => p.relation === 'transitive'],
  ['vulnerable', 'Vulnerable', (p) => p.status === 'vulnerable' || p.status === 'malicious'],
  ['outdated', 'Outdated', (p) => p.status === 'outdated'],
  ['secure', 'No known flaws', (p) => p.status === 'secure'],
]
const ORDER = { malicious: 0, vulnerable: 1, outdated: 2, unchecked: 3, secure: 4 }
const PAGE = 25

export default function Inventory({ report }: { report: Report }) {
  const [filter, setFilter] = useState('all')
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState<number | null>(null)
  const [shown, setShown] = useState(PAGE)

  const test = FILTERS.find(([key]) => key === filter)![2]
  const rows = report.packages
    .filter((p) => test(p) && p.name.includes(query.trim().toLowerCase()))
    .sort((a, b) => ORDER[a.status ?? 'secure'] - ORDER[b.status ?? 'secure'] || a.name.localeCompare(b.name))

  return (
    <Section id="inventory" number="03" title="Dependency inventory" hint="Every package: the ones you list (direct) and the ones they pull in (transitive).">
      <div className="filters no-print">
        {FILTERS.map(([key, label, match]) => (
          <button
            type="button"
            key={key}
            className={filter === key ? 'chip selected' : 'chip'}
            aria-pressed={filter === key}
            onClick={() => {
              setFilter(key)
              setShown(PAGE)
            }}
          >
            {label} <b>{report.packages.filter(match).length}</b>
          </button>
        ))}
        <input type="search" placeholder="Search packages" aria-label="Search packages" value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      <div className="table-wrap">
        <table className="repos inventory">
          <thead>
            <tr>
              <th>Package</th>
              <th>Version</th>
              <th>Latest</th>
              <th>Type</th>
              <th>Status</th>
              <th>Scorecard</th>
              <th>Licence</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, shown).map((p) => (
              <Fragment key={p.id}>
                <tr>
                  <td>
                    <button type="button" className="linkish" aria-expanded={open === p.id} onClick={() => setOpen(open === p.id ? null : p.id)}>
                      {open === p.id ? '▾' : '▸'} {p.name}
                    </button>
                  </td>
                  <td>{p.version ?? '—'}</td>
                  <td>{p.latest_version ?? '—'}</td>
                  <td>
                    <span className={`tag ${p.relation}`}>{p.relation === 'direct' ? 'Direct' : 'Transitive'}</span>
                  </td>
                  <td>
                    <Status value={p.status} /> {p.worst_severity && <SeverityPill value={p.worst_severity} />}
                  </td>
                  <td>{p.scorecard_score != null ? `${p.scorecard_score}/10` : '—'}</td>
                  <td>{p.license ?? '—'}</td>
                </tr>
                {open === p.id && (
                  <tr className="expanded">
                    <td colSpan={7}>
                      <p>
                        {p.relation === 'direct'
                          ? `Listed in ${p.file_path}:${p.line} as "${p.name}${p.specifier}"${p.pinned ? '' : ' (not pinned)'}${p.hashed ? ', with a hash' : ', no hash'}.`
                          : `Not listed by you. Pulled in by packages in ${p.file_path}; the version is an estimate.`}
                      </p>
                      <p>
                        Released {day(p.released_at)} · latest release {day(p.latest_released_at)}
                        {p.yanked && ' · this version was yanked'}
                        {p.deprecated && ' · project is deprecated or archived'} ·{' '}
                        <a href={pypiUrl(p.name, p.version)} target="_blank" rel="noreferrer">PyPI</a>
                        {p.repository && (
                          <>
                            {' · '}
                            <a href={`https://github.com/${p.repository}`} target="_blank" rel="noreferrer">{p.repository}</a>
                            {p.stars != null && ` (★ ${p.stars.toLocaleString()})`}
                          </>
                        )}
                      </p>
                      {!!p.paths?.length && (
                        <>
                          <b>
                            {p.path_count} dependency path{p.path_count === 1 ? '' : 's'}
                          </b>
                          {p.paths.map((path) => (
                            <Chain key={path.join('>')} path={path} />
                          ))}
                        </>
                      )}
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
      {!rows.length && <p className="muted">No package matches.</p>}
      {rows.length > shown && (
        <button type="button" className="btn-ghost no-print" onClick={() => setShown(shown + 100)}>
          Show more ({rows.length - shown} left)
        </button>
      )}
    </Section>
  )
}
