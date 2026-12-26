import { AuthProvider, useAuth } from './auth/AuthContext'
import AppShell from './layout/AppShell'
import LoginPage from './pages/LoginPage'
import './App.css'
import './Shell.css'

function Root() {
  const { user, loading } = useAuth()
  if (user) return <AppShell />
  // Keep the login form mounted during sign-in so it can show errors.
  if (loading && localStorage.getItem('access_token')) return (
      <div className="boot">
        <picture>
          <source media="(prefers-color-scheme: dark)" srcSet="/brand/favicon-dark.png" />
          <img src="/brand/favicon-light.png" alt="" width="48" height="48" />
        </picture>
        Loading…
      </div>
    )
  return <LoginPage />
}

export default function App() {
  return (
    <AuthProvider>
      <Root />
    </AuthProvider>
  )
}
