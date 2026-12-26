import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { login as apiLogin, getProfile, type UserData } from '../api/auth'
import { ApiError, ACCESS_KEY, REFRESH_KEY, SESSION_EXPIRED, clearTokens } from '../api/client'

export type AuthContextValue = {
  user: UserData | null
  loading: boolean
  error: string | null
  signIn: (email: string, password: string) => Promise<UserData | null>
  signOut: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserData | null>(null)
  const [loading, setLoading] = useState(
    () => typeof window !== 'undefined' && !!localStorage.getItem(ACCESS_KEY),
  )
  const [error, setError] = useState<string | null>(null)

  const signIn = useCallback(async (email: string, password: string) => {
    setLoading(true)
    setError(null)
    try {
      const data = await apiLogin(email, password)
      localStorage.setItem(ACCESS_KEY, data.access_token)
      localStorage.setItem(REFRESH_KEY, data.refresh_token)
      const profile = await getProfile()
      setUser(profile)
      return profile
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Login failed')
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  const signOut = useCallback(() => {
    clearTokens()
    setUser(null)
    setLoading(false)
    setError(null)
  }, [])

  useEffect(() => {
    window.addEventListener(SESSION_EXPIRED, signOut)
    return () => window.removeEventListener(SESSION_EXPIRED, signOut)
  }, [signOut])

  useEffect(() => {
    if (!localStorage.getItem(ACCESS_KEY)) return
    getProfile()
      .then(setUser)
      .catch((e: unknown) => {
        // A server restart or network blip must not sign the user out.
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) clearTokens()
        else setError('Could not reach the server. Reload the page to try again.')
        setUser(null)
      })
      .finally(() => setLoading(false))
  }, [])

  const value = useMemo(
    () => ({ user, loading, error, signIn, signOut }),
    [user, loading, error, signIn, signOut],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
