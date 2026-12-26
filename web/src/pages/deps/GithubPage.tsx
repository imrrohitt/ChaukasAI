import { useState, type FormEvent } from 'react'
import { depsApi, type Source, type Token } from '../../api/deps'
import { navigate } from '../../router'
import AddSource from './AddSource'
import { Modal, PageHead, useAction, useDeps } from './common'
import { ago, Spinner } from './shared'

function EditSource({ source, tokens, onClose, onSaved }: {
  source: Source
  tokens: Token[]
  onClose: () => void
  onSaved: () => Promise<void>
}) {
  const [url, setUrl] = useState(source.url)
  const [tokenId, setTokenId] = useState(source.token ? String(source.token.id) : '')
  const { busy, run, note } = useAction(onSaved)

  async function save(event: FormEvent) {
    event.preventDefault()
    const ok = await run(async () => {
      await depsApi.updateSource(source.id, url, tokenId ? Number(tokenId) : null)
    })
    if (ok) onClose()
  }

  return (
    <Modal title={`Edit ${source.target}`} onClose={onClose}>
      <form onSubmit={save}>
        <div className="choice-body plain">
          <label htmlFor="s-url">GitHub link</label>
          <input id="s-url" required value={url} onChange={(e) => setUrl(e.target.value)} />
          <label htmlFor="s-token">Token</label>
          <select id="s-token" value={tokenId} onChange={(e) => setTokenId(e.target.value)}>
            <option value="">No token (public repositories only)</option>
            {tokens.map((t) => <option key={t.id} value={t.id}>{t.name} · @{t.login}</option>)}
          </select>
          <small>Saving fetches the repositories again. Changing the link takes the old link’s repositories off the list; their history is kept.</small>
        </div>
        {note}
        <div className="modal-foot">
          <button type="button" className="btn-ghost" onClick={onClose}>Cancel</button>
          <button className="btn-primary small" disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button>
        </div>
      </form>
    </Modal>
  )
}

function Row({ source, canScan, canManage, onEdit, reload }: {
  source: Source
  canScan: boolean
  canManage: boolean
  onEdit: () => void
  reload: () => Promise<void>
}) {
  const [confirming, setConfirming] = useState(false)
  const { busy, run, note } = useAction(reload)
  const syncing = source.sync_status === 'queued' || source.sync_status === 'syncing'

  return (
    <tr>
      <td>
        <div className="who">
          {source.avatar_url ? <img src={source.avatar_url} alt="" /> : <span className="avatar">{source.target[0]}</span>}
          <div>
            <a href={source.url} target="_blank" rel="noreferrer"><strong>{source.target}</strong></a>
            <small>{source.kind === 'repository' ? 'Single repository' : (source.account_type ?? 'Account')}</small>
          </div>
        </div>
      </td>
      <td data-label="Token">
        {source.token ? <>🔑 {source.token.name}<small>••••{source.token.hint}</small></> : '🌐 Public, no token'}
      </td>
      <td data-label="Status">
        {syncing ? (
          <span className="pill info"><Spinner />{source.sync_status === 'queued' ? 'Queued' : 'Fetching'}</span>
        ) : source.sync_status === 'failed' ? (
          <span className="pill poor">Fetch failed</span>
        ) : (
          <span className="pill good">Connected</span>
        )}
        <small>fetched {ago(source.synced_at)}</small>
        {source.sync_error && <small className="bad">{source.sync_error}</small>}
      </td>
      <td data-label="Repositories">
        <strong>{source.repo_count}</strong> fetched
        <small>
          {source.scanned_count} scanned · <span className={source.vulnerabilities ? 'bad' : ''}>{source.vulnerabilities} vulnerabilities</span>
        </small>
      </td>
      <td>
        <div className="actions end">
          {confirming ? (
            <>
              <button type="button" className="btn-ghost danger" disabled={busy} onClick={() => run(() => depsApi.deleteSource(source.id).then(() => undefined))}>Yes, delete</button>
              <button type="button" className="btn-ghost" onClick={() => setConfirming(false)}>Keep</button>
            </>
          ) : (
            <>
              {canScan && (
                <>
                  <button type="button" className="btn-ghost" disabled={busy || syncing} onClick={() => run(async () => { await depsApi.syncSource(source.id) })}>Sync</button>
                  <button
                    type="button"
                    className="btn-ghost"
                    disabled={busy || syncing || !source.repo_count}
                    onClick={() => run(async () => {
                      const r = await depsApi.scanSource(source.id)
                      return `${r.queued} scans queued.${r.left_out ? ` ${r.left_out} more: press again later.` : ''}`
                    })}
                  >
                    Scan all
                  </button>
                </>
              )}
              {canManage && (
                <>
                  <button type="button" className="btn-ghost" disabled={syncing} onClick={onEdit}>Edit</button>
                  <button type="button" className="btn-ghost danger" onClick={() => setConfirming(true)}>Delete</button>
                </>
              )}
            </>
          )}
        </div>
        {note}
      </td>
    </tr>
  )
}

export default function GithubPage() {
  const { data, error, reload, can } = useDeps()
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<Source | null>(null)
  const canManage = can('manage')

  return (
    <>
      <PageHead title="GitHub" text="Organizations, users and repositories connected to your company." worker={data?.worker}>
        {canManage && data && <button type="button" className="btn-primary small" onClick={() => setAdding(true)}>+ Add from GitHub</button>}
      </PageHead>
      {error && <div className="auth-error" role="alert">{error}</div>}
      {data && (
        <section className="panel">
          {data.sources.length ? (
            <table className="repos">
              <thead><tr><th>GitHub</th><th>Token</th><th>Status</th><th>Repositories</th><th><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>
                {data.sources.map((s) => (
                  <Row key={s.id} source={s} canScan={can('scan')} canManage={canManage} onEdit={() => setEditing(s)} reload={reload} />
                ))}
              </tbody>
            </table>
          ) : (
            <p className="muted">Nothing connected yet. Use “+ Add from GitHub” and paste an organization, user or repository link.</p>
          )}
        </section>
      )}
      {adding && data && (
        <AddSource tokens={data.tokens} sources={data.sources} onChanged={reload} onClose={() => setAdding(false)} onView={() => navigate('/deps/repositories')} />
      )}
      {editing && data && <EditSource source={editing} tokens={data.tokens} onClose={() => setEditing(null)} onSaved={reload} />}
    </>
  )
}
