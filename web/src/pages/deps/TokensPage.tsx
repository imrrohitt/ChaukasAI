import { useState, type FormEvent } from 'react'
import { depsApi, type Token } from '../../api/deps'
import { Modal, PageHead, useAction, useDeps, type DepsData } from './common'
import { ago } from './shared'

function TokenForm({ token, onClose, onSaved }: { token: Token | null; onClose: () => void; onSaved: () => Promise<void> }) {
  const [name, setName] = useState(token?.name ?? '')
  const [secret, setSecret] = useState('')
  const { busy, run, note } = useAction(onSaved)

  async function save(event: FormEvent) {
    event.preventDefault()
    const ok = await run(async () => {
      if (token) await depsApi.updateToken(token.id, { name, ...(secret ? { token: secret } : {}) })
      else await depsApi.addToken(name, secret)
    })
    if (ok) onClose()
  }

  return (
    <Modal title={token ? `Edit ${token.name}` : 'New token'} onClose={onClose}>
      <form onSubmit={save}>
        <div className="choice-body plain">
          <label htmlFor="t-name">Name</label>
          <input id="t-name" required maxLength={80} placeholder="e.g. Backend team" value={name} onChange={(e) => setName(e.target.value)} />
          <label htmlFor="t-value">{token ? 'New token value (leave empty to keep the current one)' : 'Personal access token'}</label>
          <input id="t-value" type="password" required={!token} autoComplete="off" spellCheck={false} placeholder={token ? `current: ••••${token.hint}` : 'github_pat_… or ghp_…'} value={secret} onChange={(e) => setSecret(e.target.value)} />
          <small>The token is checked with GitHub, stored encrypted and never shown again.</small>
        </div>
        {note}
        <div className="modal-foot">
          <button type="button" className="btn-ghost" onClick={onClose}>Cancel</button>
          <button className="btn-primary small" disabled={busy}>{busy ? 'Checking…' : token ? 'Save changes' : 'Verify and save'}</button>
        </div>
      </form>
    </Modal>
  )
}

function Row({ token, data, canManage, onEdit, reload }: {
  token: Token
  data: DepsData
  canManage: boolean
  onEdit: () => void
  reload: () => Promise<void>
}) {
  const [confirming, setConfirming] = useState(false)
  const { busy, run, note } = useAction(reload)
  const inUse = token.source_count + token.repository_count > 0
  const usedBy = data.sources.filter((s) => s.token?.id === token.id).map((s) => s.target)
  // Classic "repo" scope can also write; this product only needs to read.
  const canWrite = !!token.scopes?.split(', ').includes('repo')

  return (
    <tr>
      <td>
        <strong>{token.name}</strong>
        <small>@{token.login} · ••••{token.hint}</small>
        {canWrite && <small className="bad">Can also write to repositories. A read-only token is safer.</small>}
      </td>
      <td data-label="Status">
        <span className={`pill ${token.status === 'active' ? 'good' : 'poor'}`}>{token.status === 'active' ? 'Working' : 'Invalid'}</span>
        <small>{token.expires_at ? `expires ${new Date(token.expires_at).toLocaleDateString()}` : 'no expiry reported'}</small>
        {token.last_error && <small className="bad">{token.last_error}</small>}
      </td>
      <td data-label="Used by">
        {token.source_count} GitHub entr{token.source_count === 1 ? 'y' : 'ies'}
        {token.repository_count > 0 && ` · ${token.repository_count} mapped`}
        {usedBy.length > 0 && <small>{usedBy.join(', ')}</small>}
      </td>
      <td data-label="GitHub limit">
        {token.rate_remaining ?? '—'}{token.rate_limit ? ` / ${token.rate_limit}` : ''}
        <small>used {ago(token.last_used_at)}</small>
      </td>
      <td>
        {canManage && (
          <div className="actions end">
            {confirming ? (
              <>
                <button type="button" className="btn-ghost danger" disabled={busy} onClick={() => run(() => depsApi.deleteToken(token.id).then(() => undefined))}>Yes, delete</button>
                <button type="button" className="btn-ghost" onClick={() => setConfirming(false)}>Keep</button>
              </>
            ) : (
              <>
                <button type="button" className="btn-ghost" disabled={busy} onClick={() => run(async () => ((await depsApi.checkToken(token.id)).status === 'active' ? 'Token works' : ''))}>Test</button>
                <button type="button" className="btn-ghost" onClick={onEdit}>Edit</button>
                <button type="button" className="btn-ghost danger" disabled={inUse} title={inUse ? 'In use: change or delete what uses it first' : undefined} onClick={() => setConfirming(true)}>Delete</button>
              </>
            )}
          </div>
        )}
        {note}
      </td>
    </tr>
  )
}

export default function TokensPage() {
  const { data, error, reload, can } = useDeps()
  const [editing, setEditing] = useState<Token | 'new' | null>(null)
  const canManage = can('manage')

  return (
    <>
      <PageHead title="Tokens" text="GitHub personal access tokens saved for your company.">
        {canManage && <button type="button" className="btn-primary small" onClick={() => setEditing('new')}>+ New token</button>}
      </PageHead>
      {error && <div className="auth-error" role="alert">{error}</div>}
      {data && (
        <div className="split">
          <section className="panel">
            {data.tokens.length ? (
              <table className="repos">
                <thead><tr><th>Token</th><th>Status</th><th>Used by</th><th>GitHub requests left</th><th><span className="sr-only">Actions</span></th></tr></thead>
                <tbody>
                  {data.tokens.map((t) => <Row key={t.id} token={t} data={data} canManage={canManage} onEdit={() => setEditing(t)} reload={reload} />)}
                </tbody>
              </table>
            ) : (
              <p className="muted">No tokens yet. Add one to reach private repositories.</p>
            )}
          </section>
          <aside className="panel help">
            <h2>Create a token on GitHub</h2>
            <ol>
              <li>Open <a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noreferrer">New fine-grained token</a>.</li>
              <li>Pick the owner (you or your organization) and the repositories.</li>
              <li>Repository permissions: <b>Contents: Read</b> and <b>Metadata: Read</b>. Nothing else.</li>
              <li>Generate, copy, and paste it here with “+ New token”.</li>
            </ol>
            <p className="muted">Organization tokens may need an owner’s approval before they work.</p>
          </aside>
        </div>
      )}
      {editing && <TokenForm token={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onSaved={reload} />}
    </>
  )
}
