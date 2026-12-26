import { useState } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type Source } from '../../api/deps'
import { ago, Spinner } from './shared'

function SourceCard({ source, canScan, canManage, onChanged, onView }: {
  source: Source
  canScan: boolean
  canManage: boolean
  onChanged: () => Promise<void>
  onView: (id: number) => void
}) {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ text: string; bad?: boolean } | null>(null)
  const [confirming, setConfirming] = useState(false)
  const syncing = source.sync_status === 'queued' || source.sync_status === 'syncing'

  async function run(work: () => Promise<string>) {
    setBusy(true)
    setMessage(null)
    try {
      const text = await work()
      await onChanged()
      setMessage(text ? { text } : null)
    } catch (e) {
      setMessage({ text: errorMessage(e), bad: true })
    } finally {
      setBusy(false)
    }
  }

  return (
    <li className="card">
      <div className="card-head">
        {source.avatar_url ? <img src={source.avatar_url} alt="" /> : <span className="avatar">{source.target[0]}</span>}
        <div>
          <a href={source.url} target="_blank" rel="noreferrer"><strong>{source.target}</strong></a>
          <small>{source.kind === 'repository' ? 'Single repository' : (source.account_type ?? 'Account')}</small>
        </div>
        {syncing ? (
          <span className="pill info"><Spinner />{source.sync_status === 'queued' ? 'Queued' : 'Fetching'}</span>
        ) : source.sync_status === 'failed' ? (
          <span className="pill poor">Fetch failed</span>
        ) : (
          <span className="pill good">Connected</span>
        )}
      </div>

      <p className="via">
        {source.token ? (
          <>🔑 via token <b>{source.token.name}</b> ••••{source.token.hint}{source.token.status === 'invalid' && <span className="pill poor">invalid</span>}</>
        ) : (
          '🌐 public access, no token'
        )}
      </p>

      <dl className="counts">
        <div><dt>Repositories fetched</dt><dd>{source.repo_count}</dd></div>
        <div><dt>Scanned</dt><dd>{source.scanned_count}</dd></div>
        <div><dt>Vulnerabilities</dt><dd className={source.vulnerabilities ? 'bad' : ''}>{source.vulnerabilities}</dd></div>
      </dl>
      <p className="muted">
        Last fetched {ago(source.synced_at)}
        {source.active_scans > 0 && <> · <Spinner />{source.active_scans} scan{source.active_scans > 1 ? 's' : ''} running</>}
        {source.truncated && ' · only the first 1000 repositories are listed'}
      </p>
      {source.sync_error && <div className="auth-error">{source.sync_error}</div>}
      {message && <div className={message.bad ? 'auth-error' : 'notice'} role="status">{message.text}</div>}

      <div className="actions">
        <button type="button" className="btn-ghost" onClick={() => onView(source.id)}>View repositories</button>
        {canScan && (
          <>
            <button type="button" className="btn-ghost" disabled={busy || syncing} onClick={() => run(async () => { await depsApi.syncSource(source.id); return '' })}>
              Sync now
            </button>
            <button
              type="button"
              className="btn-ghost"
              disabled={busy || syncing || !source.repo_count}
              onClick={() => run(async () => {
                const r = await depsApi.scanSource(source.id)
                return `${r.queued} scans queued.${r.left_out ? ` ${r.left_out} more: press again when these finish.` : ''}`
              })}
            >
              Scan all
            </button>
          </>
        )}
        {canManage &&
          (confirming ? (
            <>
              <button type="button" className="btn-ghost danger" disabled={busy} onClick={() => run(async () => { await depsApi.deleteSource(source.id); return '' })}>
                Yes, disconnect
              </button>
              <button type="button" className="btn-ghost" onClick={() => setConfirming(false)}>Keep</button>
            </>
          ) : (
            <button type="button" className="btn-ghost danger" onClick={() => setConfirming(true)}>Disconnect</button>
          ))}
      </div>
    </li>
  )
}

export default function Sources({ sources, ...rest }: {
  sources: Source[]
  canScan: boolean
  canManage: boolean
  onChanged: () => Promise<void>
  onView: (id: number) => void
}) {
  return <ul className="cards">{sources.map((s) => <SourceCard key={s.id} source={s} {...rest} />)}</ul>
}
