import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type Connection, type RepositoryList } from '../../api/deps'
import { useAuth } from '../../auth/AuthContext'
import Repositories from './Repositories'
import Sources from './Sources'

function Cooldown({ canManage }: { canManage: boolean }) {
  const [days, setDays] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    depsApi.settings().then((s) => setDays(String(s.cooldown_days))).catch((e) => setMessage(errorMessage(e)))
  }, [])

  async function save(event: FormEvent) {
    event.preventDefault()
    try {
      await depsApi.updateSettings(Number(days))
      setMessage('Saved')
    } catch (e) {
      setMessage(errorMessage(e))
    }
  }

  return (
    <form className="cooldown" onSubmit={save}>
      <label htmlFor="cooldown">Cooldown (days)</label>
      <input
        id="cooldown"
        type="number"
        min={0}
        max={90}
        required
        value={days}
        disabled={!canManage}
        onChange={(e) => { setDays(e.target.value); setMessage('') }}
      />
      {canManage && <button className="btn-ghost">Save</button>}
      <small role="status">{message}</small>
    </form>
  )
}

export default function DepsPage() {
  const { user } = useAuth()
  const can = (action: string) => !!user?.full_access || !!user?.permissions?.includes(`deps:${action}`)

  const [accounts, setAccounts] = useState<Connection[] | null>(null)
  const [data, setData] = useState<RepositoryList | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async (refresh = false) => {
    setLoading(true)
    setError('')
    try {
      setAccounts(await depsApi.connections())
      setData(await depsApi.repositories(refresh))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Chaukas Deps</h1>
          <p>Check the Python dependencies of your GitHub repositories.</p>
        </div>
        <Cooldown canManage={can('manage')} />
      </header>
      {error && <div className="auth-error" role="alert">{error}</div>}
      {!accounts ? (
        loading && <p className="muted">Loading…</p>
      ) : (
        <>
          <Sources accounts={accounts} canManage={can('manage')} onChanged={() => void load()} />
          <Repositories
            data={data}
            accounts={accounts}
            loading={loading}
            canScan={can('scan')}
            canManage={can('manage')}
            onRefresh={() => void load(true)}
            onChanged={() => void load()}
          />
        </>
      )}
    </>
  )
}
