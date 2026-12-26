import type { Layer, Report, Scorecard } from '../../../api/deps'
import { LAYER_HELP } from '../glossary'
import { day, Section, SeverityPill } from './common'

const result = (score: number) => (score < 0 ? ['Not assessed', ''] : score >= 8 ? ['Pass', 'good'] : score >= 4 ? ['Partial', 'fair'] : ['Fail', 'poor'])

function Checks({ card }: { card: Scorecard }) {
  return (
    <div className="table-wrap">
      <table className="repos">
        <thead>
          <tr>
            <th>Security check</th>
            <th>Result</th>
            <th>Score</th>
            <th>Why</th>
          </tr>
        </thead>
        <tbody>
          {[...card.checks]
            .sort((a, b) => (a.score < 0 ? 11 : a.score) - (b.score < 0 ? 11 : b.score))
            .map((check) => {
              const [label, tone] = result(check.score)
              return (
                <tr key={check.name}>
                  <td>
                    {check.url ? (
                      <a href={check.url} target="_blank" rel="noreferrer" title={check.about ?? undefined}>
                        {check.name.replaceAll('-', ' ')}
                      </a>
                    ) : (
                      check.name
                    )}
                  </td>
                  <td>
                    <span className={`pill ${tone}`}>{label}</span>
                  </td>
                  <td>{check.score < 0 ? '—' : `${check.score}/10`}</td>
                  <td>{check.reason}</td>
                </tr>
              )
            })}
        </tbody>
      </table>
    </div>
  )
}

const HYGIENE: [Layer, string][] = [
  ['pin', 'Version pin'],
  ['hash', 'Hash verify'],
  ['cooldown', 'Cooldown'],
  ['vulnerability', 'Package source'],
]

export default function SupplyChain({ report }: { report: Report }) {
  const own = report.repository_scorecard
  const users = (repo: string) => report.packages.filter((p) => p.repository === repo).map((p) => p.name)
  const cards = Object.entries(report.scorecards).sort(([, a], [, b]) => a.score - b.score)
  const hygiene = report.findings.filter((f) => !f.vuln_id)

  return (
    <Section
      id="scorecard"
      number="06"
      title="Supply chain and OpenSSF Scorecard"
      hint="How projects are maintained: reviews, branch protection, releases. This is about practices, not known vulnerabilities."
    >
      <h3>Your repository</h3>
      {own?.data ? (
        <details className="vuln">
          <summary>
            <strong>{report.repository}</strong>
            <span>
              {own.data.score}/10 · assessed {day(own.data.date)}
            </span>
          </summary>
          <Checks card={own.data} />
        </details>
      ) : (
        <p className="muted">
          {own?.status === 'private'
            ? 'This repository is private, so its name was not sent to the public Scorecard service.'
            : own?.status === 'error'
              ? 'The Scorecard service could not be reached.'
              : 'No published Scorecard. Add the OpenSSF Scorecard GitHub Action to this repository to get one.'}
        </p>
      )}

      <h3>Dependencies, weakest first</h3>
      {!cards.length && <p className="muted">No Scorecard data for these packages.</p>}
      {cards.map(([repo, card]) => (
        <details className="vuln" key={repo}>
          <summary>
            <span className={`pill ${card.score >= 7 ? 'good' : card.score >= 4 ? 'fair' : 'poor'}`}>{card.score}/10</span>
            <strong>{users(repo).join(', ')}</strong>
            <span>
              {repo} · assessed {day(card.date)}
            </span>
          </summary>
          <Checks card={card} />
        </details>
      ))}

      <h3>Install hygiene in your files</h3>
      {!hygiene.length && <p className="muted">No issues.</p>}
      {HYGIENE.map(([layer, label]) => {
        const items = hygiene.filter((f) => f.layer === layer)
        if (!items.length) return null
        return (
          <details className="vuln" key={layer}>
            <summary>
              <strong>{label}</strong>
              <span>
                {items.length} item{items.length > 1 ? 's' : ''} · {LAYER_HELP[layer]}
              </span>
            </summary>
            <ol className="findings">
              {items.map((f) => (
                <li key={f.id}>
                  <SeverityPill value={f.severity} /> <strong>{f.title}</strong>
                  <p>{f.explanation}</p>
                  <p className="fix">
                    <b>Fix:</b> {f.fix}
                  </p>
                  <small>
                    {f.file_path}
                    {f.line ? `:${f.line}` : ''}
                  </small>
                </li>
              ))}
            </ol>
          </details>
        )
      })}
    </Section>
  )
}
