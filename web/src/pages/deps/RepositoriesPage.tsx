import { useEffect, useState, type FormEvent } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi } from '../../api/deps'
import { linkTo } from '../../router'
import { PageHead, useDeps } from './common'
import MapDialog from './MapDialog'
import Repositories from './Repositories'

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
      <input id="cooldown" type="number" min={0} max={90} required value={days} disabled={!canManage} onChange={(e) => { setDays(e.target.value); setMessage('') }} />
      {canManage && <button className="btn-ghost">Save</button>}
      <small role="status">{message}</small>
    </form>
  )
}

export default function RepositoriesPage() {
  const { data, error, reload, can } = useDeps()
  const [mapping, setMapping] = useState(false)

  return (
    <>
      <PageHead title="Repositories & scans" text="Choose which token reads each repository, scan it and follow its history." worker={data?.worker}>
        <Cooldown canManage={can('manage')} />
        {can('manage') && data && <button type="button" className="btn-primary small" onClick={() => setMapping(true)}>Connect repositories to a token</button>}
      </PageHead>
      {error && <div className="auth-error" role="alert">{error}</div>}
      {data && (
        <>
          {!data.sources.length && (
            <div className="notice">
              Nothing is connected yet. Start on the <a {...linkTo('/deps/github')}>GitHub page</a>, or connect repositories to a saved token.
            </div>
          )}
          <Repositories repositories={data.repositories} sources={data.sources} tokens={data.tokens} canScan={can('scan')} canManage={can('manage')} onChanged={reload} />
        </>
      )}
      {mapping && data && <MapDialog tokens={data.tokens} onClose={() => setMapping(false)} onSaved={reload} />}
    </>
  )
}
