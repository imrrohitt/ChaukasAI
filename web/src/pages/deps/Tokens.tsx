import { useState } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type Source, type Token } from '../../api/deps'
import { ago } from './shared'

function TokenCard({ token, sources, canManage, onChanged }: {
  token: Token
  sources: Source[]
  canManage: boolean
  onChanged: () => Promise<void>
}) {
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')
  // Classic "repo" scope can also write; this product only needs to read.
  const canWrite = !!token.scopes?.split(', ').includes('repo')

  async function remove() {
    try {
      await depsApi.deleteToken(token.id)
      await onChanged()
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  return (
    <li className="card">
      <div className="card-head">
        {token.avatar_url ? <img src={token.avatar_url} alt="" /> : <span className="avatar">🔑</span>}
        <div>
          <strong>{token.name}</strong>
          <small>@{token.login} · ••••{token.hint}</small>
        </div>
        <span className={`pill ${token.status === 'active' ? 'good' : 'poor'}`}>{token.status === 'active' ? 'Working' : 'Invalid'}</span>
      </div>
      <dl className="counts">
        <div><dt>Used by</dt><dd>{token.source_count} source{token.source_count === 1 ? '' : 's'}</dd></div>
        <div><dt>Last used</dt><dd>{ago(token.last_used_at)}</dd></div>
        <div><dt>GitHub requests left</dt><dd>{token.rate_remaining ?? '—'}{token.rate_limit ? ` / ${token.rate_limit}` : ''}</dd></div>
      </dl>
      <p className="muted">
        {token.expires_at ? `Expires ${new Date(token.expires_at).toLocaleDateString()}` : 'No expiry date reported'}
        {sources.length > 0 && ` · ${sources.map((s) => s.target).join(', ')}`}
      </p>
      {token.last_error && <div className="auth-error">{token.last_error}</div>}
      {canWrite && <div className="warning">This token can also write to repositories. A read-only fine-grained token is safer.</div>}
      {error && <div className="auth-error" role="alert">{error}</div>}
      {canManage && (
        <div className="actions">
          {confirming ? (
            <>
              <button type="button" className="btn-ghost danger" onClick={remove}>Yes, delete token</button>
              <button type="button" className="btn-ghost" onClick={() => setConfirming(false)}>Keep</button>
            </>
          ) : (
            <button type="button" className="btn-ghost danger" disabled={token.source_count > 0} onClick={() => setConfirming(true)}>
              Delete
            </button>
          )}
          {token.source_count > 0 && <small className="muted">Disconnect its sources to delete it.</small>}
        </div>
      )}
    </li>
  )
}

export default function Tokens({ tokens, sources, canManage, onChanged }: {
  tokens: Token[]
  sources: Source[]
  canManage: boolean
  onChanged: () => Promise<void>
}) {
  if (!tokens.length) {
    return <div className="empty"><p>No tokens saved. Use “Add from GitHub” to add one.</p></div>
  }
  return (
    <ul className="cards">
      {tokens.map((t) => (
        <TokenCard key={t.id} token={t} sources={sources.filter((s) => s.token?.id === t.id)} canManage={canManage} onChanged={onChanged} />
      ))}
    </ul>
  )
}
