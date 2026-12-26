import { useEffect, useRef, useState, type FormEvent } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type Source, type Token } from '../../api/deps'
import { Spinner } from './shared'

type Access = 'saved' | 'new' | 'public'

const NEW_TOKEN_URL = 'https://github.com/settings/personal-access-tokens/new'

/** Three steps: choose how to reach GitHub, say what to connect, watch it being fetched. */
export default function AddSource({ tokens, sources, onClose, onView, onChanged }: {
  tokens: Token[]
  sources: Source[]
  onClose: () => void
  onView: () => void
  onChanged: () => Promise<void>
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const usable = tokens.filter((t) => t.status === 'active')
  const [step, setStep] = useState<1 | 2 | 3>(1)
  const [access, setAccess] = useState<Access>(usable.length ? 'saved' : 'new')
  const [tokenId, setTokenId] = useState<number | null>(usable[0]?.id ?? null)
  const [chosen, setChosen] = useState<Token | null>(null)
  const [name, setName] = useState('')
  const [secret, setSecret] = useState('')
  const [url, setUrl] = useState('')
  const [sourceId, setSourceId] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal()
  }, [])

  const source = sources.find((s) => s.id === sourceId)

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await work()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  function chooseAccess(event: FormEvent) {
    event.preventDefault()
    void run(async () => {
      let token: Token | null = null
      if (access === 'new') {
        token = await depsApi.addToken(name, secret)
        setSecret('') // the server has it now, encrypted
        await onChanged()
        setTokenId(token.id)
        setAccess('saved')
      } else if (access === 'saved') {
        token = tokens.find((t) => t.id === tokenId) ?? null
        if (!token) throw new Error('Choose a token')
      }
      setChosen(token)
      if (token) setUrl((current) => current || `https://github.com/${token.login}`)
      setStep(2)
    })
  }

  function connect(event: FormEvent) {
    event.preventDefault()
    void run(async () => {
      const added = await depsApi.addSource(url, chosen?.id ?? null)
      await onChanged()
      setSourceId(added.id)
      setStep(3)
    })
  }

  const option = (value: Access, title: string, detail: string, disabled = false) => (
    <label className={`choice${access === value ? ' picked' : ''}${disabled ? ' off' : ''}`}>
      <input type="radio" name="access" checked={access === value} disabled={disabled} onChange={() => { setAccess(value); setError('') }} />
      <span>
        <strong>{title}</strong>
        <small>{detail}</small>
      </span>
    </label>
  )

  return (
    <dialog ref={dialog} className="modal" onClose={onClose} aria-labelledby="add-title">
      <div className="modal-head">
        <h2 id="add-title">Add from GitHub</h2>
        <button type="button" className="btn-ghost" aria-label="Close" onClick={onClose}>✕</button>
      </div>
      <ol className="steps">
        {['Access', 'GitHub link', 'Fetch'].map((label, i) => (
          <li key={label} className={step === i + 1 ? 'now' : step > i + 1 ? 'past' : ''} aria-current={step === i + 1 ? 'step' : undefined}>
            <b>{step > i + 1 ? '✓' : i + 1}</b>{label}
          </li>
        ))}
      </ol>

      {step === 1 && (
        <form onSubmit={chooseAccess}>
          {option('saved', 'Use a saved token', usable.length ? `${usable.length} token${usable.length > 1 ? 's' : ''} saved for your company` : 'No saved token yet', !usable.length)}
          {access === 'saved' && (
            <div className="choice-body">
              <label htmlFor="saved-token">Token</label>
              <select id="saved-token" value={tokenId ?? ''} onChange={(e) => setTokenId(Number(e.target.value))}>
                {usable.map((t) => <option key={t.id} value={t.id}>{t.name} · @{t.login} · ••••{t.hint}</option>)}
              </select>
            </div>
          )}
          {option('new', 'Add a new token', 'Public and private repositories the token can read')}
          {access === 'new' && (
            <div className="choice-body">
              <label htmlFor="token-name">Name for this token</label>
              <input id="token-name" required maxLength={80} placeholder="e.g. Backend team" value={name} onChange={(e) => setName(e.target.value)} />
              <label htmlFor="token-value">Personal access token</label>
              <input id="token-value" type="password" required autoComplete="off" spellCheck={false} placeholder="github_pat_… or ghp_…" value={secret} onChange={(e) => setSecret(e.target.value)} />
              <small>
                <a href={NEW_TOKEN_URL} target="_blank" rel="noreferrer">Create a fine-grained token</a> with only
                <b> Contents: Read</b> and <b>Metadata: Read</b>. It is stored encrypted and is never shown again.
              </small>
            </div>
          )}
          {option('public', 'No token', 'Public repositories only, limited to 60 GitHub requests an hour')}
          {error && <div className="auth-error" role="alert">{error}</div>}
          <div className="modal-foot">
            <button className="btn-primary small" disabled={busy}>
              {busy ? 'Checking with GitHub…' : access === 'new' ? 'Verify and save token' : 'Continue'}
            </button>
          </div>
        </form>
      )}

      {step === 2 && (
        <form onSubmit={connect}>
          <p className="verified">
            {chosen ? <>✓ Using <b>{chosen.name}</b>, verified as <b>@{chosen.login}</b></> : 'Public access, no token'}
          </p>
          <div className="choice-body plain">
            <label htmlFor="github-url">GitHub link</label>
            <input id="github-url" required autoFocus placeholder="https://github.com/your-company" value={url} onChange={(e) => setUrl(e.target.value)} />
            <small>An organization or user link fetches all of its repositories. A repository link adds just that one.</small>
          </div>
          {error && <div className="auth-error" role="alert">{error}</div>}
          <div className="modal-foot">
            <button type="button" className="btn-ghost" onClick={() => { setStep(1); setError('') }}>Back</button>
            <button className="btn-primary small" disabled={busy || !url.trim()}>{busy ? 'Connecting…' : 'Connect and fetch'}</button>
          </div>
        </form>
      )}

      {step === 3 && source && (
        <div className="fetching" role="status">
          {source.sync_status === 'failed' ? (
            <div className="auth-error">{source.sync_error}</div>
          ) : (
            <>
              <b className="big">{source.repo_count}</b>
              <p>
                {source.sync_status === 'completed' ? (
                  <>✓ repositories fetched from <b>{source.target}</b></>
                ) : (
                  <><Spinner />{source.sync_status === 'queued' ? 'Waiting for the background job…' : `Fetching from ${source.target}…`}</>
                )}
              </p>
              {source.sync_status !== 'completed' && <small className="muted">You can close this. The fetch continues in the background.</small>}
            </>
          )}
          <div className="modal-foot">
            <button type="button" className="btn-ghost" onClick={() => { setStep(2); setSourceId(null); setUrl('') }}>Add another</button>
            <button type="button" className="btn-primary small" onClick={source.sync_status === 'completed' ? onView : onClose}>
              {source.sync_status === 'completed' ? 'View repositories' : 'Close'}
            </button>
          </div>
        </div>
      )}
    </dialog>
  )
}
