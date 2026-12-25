import { useState } from 'react'
import type { FormEvent } from 'react'
import { useAuth } from '../auth/AuthContext'

export default function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { signIn, signOut, loading, error, user } = useAuth()

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    await signIn(email, password)
  }

  if (user) {
    return (
      <div className="auth-page">
        <div className="auth-body">
          <div className="auth-card">
            <div className="auth-card-header">
              <h1>Signed in</h1>
              <p>You are logged in to Chaukas</p>
            </div>
            <div className="auth-card-body">
              <p className="signed-in-copy">
                {user.name}
                <span>{user.email}</span>
              </p>
              <button type="button" className="btn-primary" onClick={signOut}>
                Sign out
              </button>
            </div>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="auth-page">
      <div className="auth-body">
        <div className="auth-card">
          <div className="auth-card-header">
            <h1>Sign in to Chaukas</h1>
            <p>Enter your credentials to access your workspace</p>
          </div>

          <div className="auth-card-body">
            <form onSubmit={handleSubmit} noValidate>
              <div className="field">
                <label htmlFor="email">Email address</label>
                <input
                  id="email"
                  type="email"
                  autoComplete="email"
                  required
                  placeholder="you@company.com"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  disabled={loading}
                />
              </div>

              <div className="field">
                <label htmlFor="password">Password</label>
                <input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  placeholder="Enter your password"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  disabled={loading}
                />
              </div>

              {error && (
                <div className="auth-error" role="alert">
                  {error}
                </div>
              )}

              <button
                type="submit"
                className="btn-primary"
                disabled={loading || !email || !password}
              >
                {loading ? 'Signing in...' : 'Sign in'}
              </button>
            </form>

            <div className="auth-hint">
              Demo account: <code>admin@example.com</code> / <code>password123</code>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
