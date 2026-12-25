import { useAuth } from '../auth/AuthContext'

export default function ProfilePage() {
  const { user } = useAuth()
  if (!user) return null
  const when = (value: string | null) => (value ? new Date(value).toLocaleString() : '—')
  const rows: [string, string][] = [
    ['Name', user.name],
    ['Email', user.email],
    ['Workspace', user.account?.name ?? '—'],
    ['Plan', user.account?.plan ?? '—'],
    ['Role', user.role?.name ?? '—'],
    ['Status', user.status],
    ['Last login', when(user.last_login_at)],
    ['Member since', when(user.created_at)],
  ]
  return (
    <>
      <header className="page-head">
        <div>
          <h1>Profile</h1>
          <p>Your account and access</p>
        </div>
      </header>
      <section className="panel">
        <dl className="details">
          {rows.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="panel">
        <h2>Chaukas Deps access</h2>
        <div className="chips">
          {(user.permissions ?? [])
            .filter((p) => p.startsWith('deps:'))
            .map((p) => <span key={p} className="pill">{p}</span>)}
        </div>
      </section>
    </>
  )
}
