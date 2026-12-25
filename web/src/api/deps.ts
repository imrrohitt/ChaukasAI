import { api } from './client'

export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'info'
export type Layer = 'malware' | 'vulnerability' | 'pin' | 'hash' | 'cooldown'

export interface Scan {
  id: number
  repository: string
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
}

export interface Connection {
  id: number
  login: string
  account_type: string
  avatar_url: string | null
  connected_at: string
}

export interface Repository {
  full_name: string
  description: string | null
  language: string | null
  html_url: string
  fork: boolean
  archived: boolean
  pushed_at: string | null
  added_id: number | null
  account: string | null
  latest_scan: Scan | null
}

export interface RepositoryList {
  repositories: Repository[]
  errors: string[]
  truncated: string[]
}

export interface Overview {
  connections: Connection[]
  repositories_scanned: number
  average_score: number | null
  critical: number
  high: number
  recent_scans: Scan[]
}

export const depsApi = {
  overview: () => api<Overview>('/deps/overview'),
  connections: () => api<Connection[]>('/deps/github'),
  connect: (username: string) => api<Connection>('/deps/github', 'POST', { username }),
  disconnect: (id: number) => api<null>(`/deps/github/${id}`, 'DELETE'),
  repositories: (refresh = false) => api<RepositoryList>(`/deps/repositories${refresh ? '?refresh=1' : ''}`),
  addRepository: (url: string) => api<Repository>('/deps/repositories', 'POST', { url }),
  removeRepository: (id: number) => api<null>(`/deps/repositories/${id}`, 'DELETE'),
  settings: () => api<{ cooldown_days: number }>('/deps/settings'),
  updateSettings: (cooldown_days: number) =>
    api<{ cooldown_days: number }>('/deps/settings', 'PATCH', { cooldown_days }),
  startScan: (full_name: string) => api<Scan>('/deps/scans', 'POST', { full_name }),
  report: (id: number) => api<Scan & { findings: Finding[] }>(`/deps/scans/${id}`),
}
