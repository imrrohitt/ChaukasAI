import { api } from './client'

export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'info'
export type Layer = 'malware' | 'vulnerability' | 'pin' | 'hash' | 'cooldown'

export type SourceKey = 'osv' | 'pypi' | 'kev' | 'epss' | 'depsdev'

export interface SourceUse {
  status: 'ok' | 'unavailable' | 'not_needed'
  checked: number
  records?: number
  found?: number
  list_size?: number
  matched?: number
  scored?: number
}

export type PackageStatus = 'malicious' | 'vulnerable' | 'outdated' | 'secure' | 'unchecked'
export type Relation = 'direct' | 'transitive'

export interface Scan {
  id: number
  repository: string
  repository_id: number
  repository_url: string
  status: 'queued' | 'running' | 'completed' | 'failed'
  error: string | null
  commit_sha: string | null
  score: number | null
  summary: {
    files?: string[]
    package_count?: number
    deductions?: Record<string, number>
    severity?: Record<Severity, number>
    layers?: Record<Layer, number>
    notes?: string[]
    sources?: Partial<Record<SourceKey, SourceUse>>
    direct_count?: number
    status_counts?: Record<PackageStatus, number>
    risk?: { vulnerability: number; supply_chain: number; dependency: number }
  }
  cooldown_days: number
  created_at: string
  finished_at: string | null
}

export interface Finding {
  id: number
  layer: Layer
  severity: Severity
  package: string | null
  version: string | null
  file_path: string
  line: number | null
  title: string
  explanation: string
  fix: string
  vuln_id: string | null
  epss: number | null
  kev: boolean
  is_new: boolean
  advisory: Advisory | null
}

export interface Advisory {
  aliases: string[]
  cvss_score: number | null
  cvss_vector: string | null
  cwes: string[]
  references: string[]
  published: string | null
  details: string
  affected_ranges: string[]
  fixes: string[]
  summary: string
  relation: Relation
}

/** Fields after `hashed` are missing on runs made before the dependency tree was recorded. */
export interface Package {
  id: number
  name: string
  specifier: string
  version: string | null
  file_path: string
  line: number | null
  pinned: boolean
  hashed: boolean
  relation: Relation
  status?: PackageStatus
  outdated?: boolean
  vulnerability_count?: number
  worst_severity?: Severity | null
  latest_version?: string | null
  latest_released_at?: string | null
  released_at?: string | null
  yanked?: boolean
  license?: string | null
  repository?: string | null
  deprecated?: boolean
  scorecard_score?: number | null
  stars?: number | null
  paths?: string[][]
  path_count?: number
}

export interface Edge {
  from: string
  to: string
  requirements: string[]
}

export interface Scorecard {
  score: number
  date: string | null
  checks: { name: string; score: number; reason: string; about: string | null; url: string | null }[]
}

export interface Remediation {
  package: string
  current: string
  recommended: string | null
  verified: boolean
  change: 'patch' | 'minor' | 'major' | 'unknown' | null
  relation: Relation
  file_path: string
  line: number | null
  severity: Severity | null
  exploited: boolean
  fixes_count: number
  path_count: number
  via: string[]
  conflicts: string[]
  warnings: string[]
}

export interface FixedFile {
  path: string
  commit_sha: string
  original: string
  content: string
  changes: { package: string; from: string; to: string; line: number | null }[]
  skipped: string[]
  warnings: string[]
}

export interface Token {
  id: number
  name: string
  hint: string
  login: string
  avatar_url: string | null
  scopes: string | null
  status: 'active' | 'invalid'
  last_error: string | null
  expires_at: string | null
  rate_limit: number | null
  rate_remaining: number | null
  last_used_at: string | null
  created_at: string
  source_count: number
  repository_count: number
}

export interface TokenRepository {
  full_name: string
  private: boolean
  language: string | null
  connected: boolean
  uses_this_token: boolean
}

export interface Source {
  id: number
  kind: 'account' | 'repository'
  target: string
  url: string
  account_type: string | null
  avatar_url: string | null
  token: Pick<Token, 'id' | 'name' | 'hint' | 'status'> | null
  sync_status: 'queued' | 'syncing' | 'completed' | 'failed'
  sync_error: string | null
  synced_at: string | null
  truncated: boolean
  repo_count: number
  scanned_count: number
  active_scans: number
  vulnerabilities: number
}

export interface Repository {
  id: number
  full_name: string
  description: string | null
  language: string | null
  html_url: string
  private: boolean
  fork: boolean
  archived: boolean
  pushed_at: string | null
  synced_at: string | null
  source_id: number
  source: string
  token_name: string | null
  token_id: number | null
  mapped: boolean
  latest_scan: Scan | null
  scan_count: number
}

export interface Run extends Scan {
  number: number
  triggered_by: string | null
  duration_seconds: number | null
  previous: { id: number; number: number; score: number } | null
  score_change: number | null
  new_count: number | null
  fixed_count: number | null
}

export interface History {
  repository: {
    id: number
    full_name: string
    html_url: string
    description: string | null
    language: string | null
    private: boolean
    connected: boolean
    source: string | null
    token_name: string | null
  }
  total_runs: number
  runs: Run[]
}

export interface FixedIssue {
  package: string | null
  version: string | null
  vuln_id: string | null
  severity: Severity
  title: string
}

export type Report = Scan & {
  findings: Finding[]
  fixed: FixedIssue[]
  previous: Run['previous']
  run_number: number | null
  packages: Package[]
  detailed: boolean
  edges: Edge[]
  scorecards: Record<string, Scorecard>
  repository_scorecard: { status: 'ok' | 'missing' | 'error' | 'private'; data: Scorecard | null } | null
  remediation: Remediation[]
}

export interface Overview {
  sources: number
  tokens: number
  repositories: number
  repositories_scanned: number
  average_score: number | null
  critical: number
  high: number
  recent_scans: Scan[]
}

export const depsApi = {
  overview: () => api<Overview>('/deps/overview'),
  status: () => api<{ worker: boolean }>('/deps/status'),
  tokens: () => api<Token[]>('/deps/tokens'),
  addToken: (name: string, token: string) => api<Token>('/deps/tokens', 'POST', { name, token }),
  deleteToken: (id: number) => api<null>(`/deps/tokens/${id}`, 'DELETE'),
  updateToken: (id: number, changes: { name?: string; token?: string }) => api<Token>(`/deps/tokens/${id}`, 'PATCH', changes),
  checkToken: (id: number) => api<Token>(`/deps/tokens/${id}/check`, 'POST'),
  tokenRepositories: (id: number) =>
    api<{ repositories: TokenRepository[]; truncated: boolean }>(`/deps/tokens/${id}/repositories`),
  mapRepositories: (token_id: number | null, repositories: string[]) =>
    api<{ mapped: number; failed: string[] }>('/deps/mapping', 'POST', { token_id, repositories }),
  updateSource: (id: number, url: string, token_id: number | null) =>
    api<Source>(`/deps/sources/${id}`, 'PATCH', { url, token_id }),
  sources: () => api<Source[]>('/deps/sources'),
  addSource: (url: string, token_id: number | null) => api<Source>('/deps/sources', 'POST', { url, token_id }),
  syncSource: (id: number) => api<Source>(`/deps/sources/${id}/sync`, 'POST'),
  scanSource: (id: number) => api<{ queued: number; left_out: number }>(`/deps/sources/${id}/scan`, 'POST'),
  deleteSource: (id: number) => api<null>(`/deps/sources/${id}`, 'DELETE'),
  repositories: () => api<Repository[]>('/deps/repositories'),
  settings: () => api<{ cooldown_days: number }>('/deps/settings'),
  updateSettings: (cooldown_days: number) =>
    api<{ cooldown_days: number }>('/deps/settings', 'PATCH', { cooldown_days }),
  startScan: (repository_id: number) => api<Scan>('/deps/scans', 'POST', { repository_id }),
  report: (id: number) => api<Report>(`/deps/scans/${id}`),
  fixedRequirements: (scan_id: number, file: string) =>
    api<FixedFile>(`/deps/scans/${scan_id}/fixed-requirements?file=${encodeURIComponent(file)}`),
  history: (repository_id: number) => api<History>(`/deps/repositories/${repository_id}`),
}
