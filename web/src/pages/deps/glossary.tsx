import type { Layer, SourceKey, SourceUse } from '../../api/deps'
import Info from './Info'

/** Plain-language meaning of everything a scan shows. Keep in step with app/services/deps/analyzer.py. */
export const SOURCES: Record<SourceKey, { name: string; role: string; what: string; why: string; url: string }> = {
  osv: {
    name: 'OSV.dev',
    role: 'Known flaws and malicious packages',
    what: 'An open vulnerability database run by Google. It collects CVE, GHSA (GitHub) and PYSEC (Python) advisories, and MAL- reports of malicious packages from OpenSSF.',
    why: 'Each package and version in your files is looked up here to see whether anyone has reported a flaw in it.',
    url: 'https://osv.dev',
  },
  depsdev: {
    name: 'deps.dev',
    role: 'Dependency tree, licences, Scorecard',
    what: 'Open Source Insights, a Google service that maps what each published package depends on, its licence and its source repository, with OpenSSF Scorecard results.',
    why: 'Shows the packages your listed packages pull in, without installing anything. Only package names, versions and public repository names are sent.',
    url: 'https://deps.dev',
  },
  pypi: {
    name: 'PyPI',
    role: 'Release dates and versions',
    what: 'The official index that pip downloads Python packages from.',
    why: 'Tells us which versions exist, when each was published (for the cooldown) and which safe version to upgrade to.',
    url: 'https://pypi.org',
  },
  kev: {
    name: 'CISA KEV',
    role: 'Flaws attacked right now',
    what: 'The Known Exploited Vulnerabilities list of the US cyber security agency (CISA).',
    why: 'A flaw on this list is already being used by attackers, so it moves to the top of your list.',
    url: 'https://www.cisa.gov/known-exploited-vulnerabilities-catalog',
  },
  epss: {
    name: 'EPSS',
    role: 'Chance of being attacked',
    what: 'Exploit Prediction Scoring System from FIRST.org: an estimate, from 0 to 100%, that a CVE will be exploited in the next 30 days.',
    why: 'Helps order flaws of the same severity: fix the likelier one first.',
    url: 'https://www.first.org/epss/',
  },
}

export const LAYER_HELP: Record<Layer, string> = {
  malware: 'A package reported as harmful on purpose, for example one that steals passwords. Remove it at once.',
  vulnerability: 'A known security flaw in the version you use. Usually fixed by upgrading.',
  pin: 'The file does not fix an exact version (name==1.2.3), so a new, unreviewed release can get installed.',
  hash: 'A hash is a fingerprint of the downloaded file. Without it pip cannot notice that a file was swapped.',
  cooldown: 'The version was published very recently. Hijacked releases are usually caught in the first few days, so it is safer to wait.',
}

export function ScoreHelp() {
  return (
    <Info label="the health score">
      <b>Health score, 0 to 100</b>
      <span>Starts at 100 and loses points: known flaws up to 60, unpinned versions up to 20, missing hashes up to 10, very new releases up to 9. A malicious package limits the score to 10.</span>
      <span>Critical flaw 20 points, high 12, medium 6, low 2, plus 10 if attackers already use it (worst one per package).</span>
    </Info>
  )
}

export function CveHelp() {
  return (
    <Info label="CVE, GHSA and PYSEC">
      <b>CVE, GHSA, PYSEC</b>
      <span>These are ID numbers of a reported flaw. CVE is the worldwide one, GHSA comes from GitHub, PYSEC from the Python advisory database. One flaw can have all three; we count it once.</span>
    </Info>
  )
}

function result(key: SourceKey, use: SourceUse) {
  if (use.status === 'unavailable') return 'Could not be reached in this run'
  if (use.status === 'not_needed') return 'Not needed: no CVE to look up'
  if (key === 'osv') return `${use.checked} packages looked up, ${use.records} advisory records returned`
  if (key === 'depsdev') return `Dependency data for ${use.found} of ${use.checked} listed packages`
  if (key === 'pypi') return `${use.found} of ${use.checked} packages found`
  if (key === 'kev') return `${use.checked} CVEs compared with ${use.list_size} listed, ${use.matched} matched`
  return `${use.scored} of ${use.checked} CVEs have a score`
}

/** The databases a scan uses. With `used` (from a finished scan) it also says what each returned. */
export function DataSources({ used }: { used?: Partial<Record<SourceKey, SourceUse>> }) {
  return (
    <ul className="sources">
      {(Object.keys(SOURCES) as SourceKey[]).map((key) => {
        const source = SOURCES[key]
        const use = used?.[key]
        return (
          <li key={key}>
            <div>
              <a href={source.url} target="_blank" rel="noreferrer"><strong>{source.name}</strong></a>
              <Info label={source.name}>
                <b>{source.name}</b>
                <span>{source.what}</span>
                <span><em>Why it is used:</em> {source.why}</span>
              </Info>
              <small>{source.role}</small>
            </div>
            {use && <p className={use.status === 'unavailable' ? 'bad' : ''}>{use.status === 'ok' ? '✓ ' : ''}{result(key, use)}</p>}
          </li>
        )
      })}
    </ul>
  )
}
