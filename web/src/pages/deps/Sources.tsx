import { useState, type FormEvent } from 'react'
import { errorMessage } from '../../api/client'
import { depsApi, type Connection } from '../../api/deps'

/** Form state for "type something, send it, show what went wrong next to the field". */
function useSubmit(send: (value: string) => Promise<string>) {
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [done, setDone] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setDone('')
    try {
      setDone(await send(value))
      setValue('')
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return { value, setValue, busy, error, done, submit }
}

function SourceForm(props: {
  id: string
  label: string
  hint: string
  placeholder: string
  action: string
  send: (value: string) => Promise<string>
}) {
  const form = useSubmit(props.send)
  return (
    <form className="source-form" onSubmit={form.submit}>
      <label htmlFor={props.id}>{props.label}</label>
      <div>
        <input id={props.id} placeholder={props.placeholder} value={form.value} onChange={(e) => form.setValue(e.target.value)} />
        <button className="btn-primary small" disabled={!form.value.trim() || form.busy}>
          {form.busy ? 'Checking…' : props.action}
        </button>
      </div>
      {form.error ? (
        <small className="field-error" role="alert">{form.error}</small>
      ) : (
        <small role="status">{form.done || props.hint}</small>
      )}
    </form>
  )
}

function Account({ account, canManage, onRemoved }: { account: Connection; canManage: boolean; onRemoved: () => void }) {
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')

  async function remove() {
    try {
      await depsApi.disconnect(account.id)
      onRemoved()
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  return (
    <li className="account">
      {account.avatar_url && <img src={account.avatar_url} alt="" />}
      <div>
        <strong>{account.login}</strong>
        <small>{error || account.account_type}</small>
      </div>
      {canManage &&
        (confirming ? (
          <>
            <button type="button" className="btn-ghost danger" onClick={remove}>Disconnect</button>
            <button type="button" className="btn-ghost" onClick={() => setConfirming(false)}>Keep</button>
          </>
        ) : (
          <button type="button" className="btn-ghost" aria-label={`Disconnect ${account.login}`} onClick={() => setConfirming(true)}>
            ✕
          </button>
        ))}
    </li>
  )
}

export default function Sources({ accounts, canManage, onChanged }: {
  accounts: Connection[]
  canManage: boolean
  onChanged: () => void
}) {
  return (
    <section className="panel">
      <h2>GitHub sources</h2>
      {accounts.length ? (
        <ul className="accounts">
          {accounts.map((a) => <Account key={a.id} account={a} canManage={canManage} onRemoved={onChanged} />)}
        </ul>
      ) : (
        <p className="muted">
          No GitHub account is connected yet.
          {canManage ? ' Connect one, or add a single repository by its link.' : ' Ask a workspace admin to connect one.'}
        </p>
      )}
      {canManage && (
        <div className="source-forms">
          <SourceForm
            id="github-account"
            label="Connect a GitHub account or organization"
            placeholder="username or github.com/username"
            hint="All its public repositories are listed. No password or token needed."
            action="Connect"
            send={async (value) => {
              const added = await depsApi.connect(value)
              onChanged()
              return `${added.login} connected.`
            }}
          />
          <SourceForm
            id="github-repository"
            label="Add one public repository"
            placeholder="https://github.com/owner/repo"
            hint="Useful for a repository outside your connected accounts."
            action="Add repository"
            send={async (value) => {
              const added = await depsApi.addRepository(value)
              onChanged()
              return `${added.full_name} added. It is at the top of the list.`
            }}
          />
        </div>
      )}
    </section>
  )
}
