import { useState } from 'react'
import type { FormEvent } from 'react'
import { useAuth } from '../auth/AuthContext'

export default function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { signIn, loading, error } = useAuth()

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    await signIn(email, password)
  }

  return (
    <div className="auth-page">
      <div className="auth-body">
        <div className="auth-card">
          <div className="auth-card-header">
            <img src="/brand/logo-dark.webp" alt="Chaukas AI" width="220" height="65" />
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

            {import.meta.env.DEV && (
              <div className="auth-hint">
                Demo account: <code>admin@example.com</code> / <code>password123</code>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
