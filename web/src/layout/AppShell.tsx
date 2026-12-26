import { useEffect, useState } from 'react'
import { useAuth } from '../auth/AuthContext'
import { MODULES } from '../modules'
import { linkTo, usePath } from '../router'
import DashboardPage from '../pages/DashboardPage'
import ProfilePage from '../pages/ProfilePage'
import OverviewPage from '../pages/deps/OverviewPage'
import TokensPage from '../pages/deps/TokensPage'
import GithubPage from '../pages/deps/GithubPage'
import RepositoriesPage from '../pages/deps/RepositoriesPage'
import ReportPage from '../pages/deps/ReportPage'
import RepoPage from '../pages/deps/RepoPage'

function page(path: string) {
  const report = path.match(/^\/deps\/scans\/(\d+)$/)
  if (report) return <ReportPage key={report[1]} scanId={Number(report[1])} />
  const repo = path.match(/^\/deps\/repos\/(\d+)$/)
  if (repo) return <RepoPage key={repo[1]} repositoryId={Number(repo[1])} />
  if (path === '/deps') return <OverviewPage />
  if (path === '/deps/tokens') return <TokensPage />
  if (path === '/deps/github') return <GithubPage />
  if (path === '/deps/repositories') return <RepositoriesPage />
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
        <a {...linkTo('/')} className="brand">
          <img src="/brand/logo-dark.webp" alt="Chaukas AI" width="180" height="53" />
        </a>
        <nav>
          {item('/', 'Dashboard', '▦')}
          <div className="nav-group">Modules</div>
          {MODULES.map((m) => (
            <div key={m.path}>
              <a {...linkTo(m.path)} className={path.startsWith(m.path) ? 'nav-item open' : 'nav-item'}>
                <span aria-hidden="true">{m.icon}</span>
                {m.label}
              </a>
              {path.startsWith(m.path) && (
                <div className="subnav">
                  {m.children.map((child) => {
                    // Reports and repository history belong to the repositories page.
                    const active =
                      path === child.path ||
                      (child.path === '/deps/repositories' && /^\/deps\/(repos|scans)\//.test(path))
                    return (
                      <a key={child.path} {...linkTo(child.path)} className={active ? 'nav-item active' : 'nav-item'} aria-current={active ? 'page' : undefined}>
                        {child.label}
                      </a>
                    )
                  })}
                </div>
              )}
            </div>
          ))}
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
        <div className="topbar">
          <button type="button" className="menu-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
            ☰ Menu
          </button>
          <img src="/brand/logo-light.webp" alt="Chaukas AI" width="136" height="40" />
        </div>
        <main>{page(path)}</main>
      </div>
    </div>
  )
}
