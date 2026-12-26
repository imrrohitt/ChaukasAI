import { useEffect, useState } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type Token, type TokenRepository } from '../../api/deps'
import { Modal, useAction } from './common'
import { Spinner } from './shared'

const LIMIT = 50

/** Choose a token, tick the repositories it should read, save. */
export default function MapDialog({ tokens, onClose, onSaved }: {
  tokens: Token[]
  onClose: () => void
  onSaved: () => Promise<void>
}) {
  const [tokenId, setTokenId] = useState('')
  const [repos, setRepos] = useState<TokenRepository[] | null>(null)
  const [loadError, setLoadError] = useState('')
  const [picked, setPicked] = useState<string[]>([])
  const [search, setSearch] = useState('')
  const { busy, run, note } = useAction(onSaved)

  useEffect(() => {
    setRepos(null)
    setPicked([])
    setLoadError('')
    if (!tokenId) return
    let stale = false
    depsApi.tokenRepositories(Number(tokenId))
      .then((r) => !stale && setRepos(r.repositories))
      .catch((e) => !stale && setLoadError(errorMessage(e)))
    return () => {
      stale = true
    }
  }, [tokenId])

  const shown = repos?.filter((r) => r.full_name.toLowerCase().includes(search.toLowerCase())) ?? []
  const toggle = (name: string) =>
    setPicked((now) => (now.includes(name) ? now.filter((n) => n !== name) : [...now, name].slice(0, LIMIT)))

  async function save() {
    await run(async () => {
      const result = await depsApi.mapRepositories(Number(tokenId), picked)
      if (result.failed.length) throw new Error(`${result.mapped} connected. Failed: ${result.failed.join('; ')}`)
      setPicked([])
      setRepos((await depsApi.tokenRepositories(Number(tokenId))).repositories)
      return `${result.mapped} repositor${result.mapped === 1 ? 'y' : 'ies'} connected to this token.`
    })
  }

  return (
    <Modal title="Connect repositories to a token" onClose={onClose}>
      <div className="choice-body plain">
        <label htmlFor="m-token">1. Token</label>
        <select id="m-token" value={tokenId} onChange={(e) => setTokenId(e.target.value)}>
          <option value="">Choose a token…</option>
          {tokens.map((t) => <option key={t.id} value={t.id}>{t.name} · @{t.login}</option>)}
        </select>
        {!tokens.length && <small>No token saved yet. Add one on the Tokens page first.</small>}
      </div>
      {tokenId && (
        <div className="choice-body plain">
          <label htmlFor="m-search">2. Repositories this token can read</label>
          {loadError ? (
            <div className="auth-error" role="alert">{loadError}</div>
          ) : !repos ? (
            <p className="muted"><Spinner />Asking GitHub…</p>
          ) : (
            <>
              <input id="m-search" placeholder="Search" value={search} onChange={(e) => setSearch(e.target.value)} />
              <ul className="picker">
                {shown.map((r) => (
                  <li key={r.full_name}>
                    <label>
                      <input type="checkbox" checked={picked.includes(r.full_name)} onChange={() => toggle(r.full_name)} />
                      <span>{r.full_name}</span>
                      {r.private && <em className="tag private">private</em>}
                      <small>{r.uses_this_token ? '✓ uses this token' : r.connected ? 'connected another way' : 'not connected'}</small>
                    </label>
                  </li>
                ))}
                {!shown.length && <li className="muted">No repository found.</li>}
              </ul>
            </>
          )}
        </div>
      )}
      {note}
      <div className="modal-foot">
        <button type="button" className="btn-ghost" onClick={onClose}>Close</button>
        <button type="button" className="btn-primary small" disabled={busy || !picked.length} onClick={save}>
          {busy ? 'Connecting…' : `Connect ${picked.length || ''} to this token`}
        </button>
      </div>
    </Modal>
  )
}
