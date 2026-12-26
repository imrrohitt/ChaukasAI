import { useEffect, useState } from 'react'
import { useAuth } from '../auth/AuthContext'
import { MODULES } from '../modules'
import { linkTo, usePath } from '../router'
import DashboardPage from '../pages/DashboardPage'
import ProfilePage from '../pages/ProfilePage'
import DepsPage from '../pages/deps/DepsPage'
import ReportPage from '../pages/deps/ReportPage'
import RepoPage from '../pages/deps/RepoPage'

function page(path: string) {
  const report = path.match(/^\/deps\/scans\/(\d+)$/)
  if (report) return <ReportPage key={report[1]} scanId={Number(report[1])} />
  const repo = path.match(/^\/deps\/repos\/(\d+)$/)
  if (repo) return <RepoPage key={repo[1]} repositoryId={Number(repo[1])} />
  if (path === '/deps') return <DepsPage />
  if (path === '/profile') return <ProfilePage />
  if (path === '/') return <DashboardPage />
  return <h1>Page not found</h1>
}

export default function AppShell() {
  const { user, signOut } = useAuth()
  const path = usePath()
  const [open, setOpen] = useState(false)

  useEffect(() => setOpen(false), [path])

  const item = (to: string, label: string, icon: string) => {
    const active = to === '/' ? path === '/' : path.startsWith(to)
    return (
      <a key={to} {...linkTo(to)} className={active ? 'nav-item active' : 'nav-item'} aria-current={active ? 'page' : undefined}>
        <span aria-hidden="true">{icon}</span>
        {label}
      </a>
    )
  }

  return (
    <div className="shell">
      <aside className={open ? 'sidebar open' : 'sidebar'}>
        <div className="brand">
          Chaukas <b>AI</b>
        </div>
        <nav>
          {item('/', 'Dashboard', '▦')}
          <div className="nav-group">Modules</div>
          {MODULES.map((m) => item(m.path, m.label, m.icon))}
          <div className="nav-group">Account</div>
          {item('/profile', 'Profile', '◉')}
        </nav>
        <div className="sidebar-foot">
          <div className="sidebar-user">
            {user?.name}
            <span>{user?.account?.name}</span>
          </div>
          <button type="button" className="btn-ghost" onClick={signOut}>
            Sign out
          </button>
        </div>
      </aside>
      <div className="content">
        <button type="button" className="menu-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
          ☰ Menu
        </button>
        <main>{page(path)}</main>
      </div>
    </div>
  )
}
