import { useEffect, useState } from 'react'
import { errorMessage } from '../api/client'
import { depsApi, type Overview } from '../api/deps'
import { useAuth } from '../auth/AuthContext'
import { linkTo } from '../router'
import { ScanTable } from './deps/shared'

export default function DashboardPage() {
  const { user } = useAuth()
  const [data, setData] = useState<Overview | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    depsApi.overview().then(setData).catch((e) => setError(errorMessage(e)))
  }, [])

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Welcome, {user?.name}</h1>
          <p>{user?.account?.name} workspace</p>
        </div>
      </header>
      {error && <div className="auth-error" role="alert">{error}</div>}
      {!data ? (
        !error && <p className="muted">Loading…</p>
      ) : (
        <>
          <div className="stats">
            <div className="stat"><span>GitHub accounts</span><b>{data.connections.map((c) => c.login).join(', ') || 'Not connected'}</b></div>
            <div className="stat"><span>Repositories scanned</span><b>{data.repositories_scanned}</b></div>
            <div className="stat"><span>Average health score</span><b>{data.average_score ?? '—'}</b></div>
            <div className="stat"><span>Critical / High findings</span><b>{data.critical} / {data.high}</b></div>
          </div>
          <section className="panel">
            <div className="panel-head">
              <h2>Recent Chaukas Deps scans</h2>
              <a className="btn-ghost" {...linkTo('/deps')}>Open Chaukas Deps</a>
            </div>
            <ScanTable scans={data.recent_scans} />
          </section>
        </>
      )}
    </>
  )
}
