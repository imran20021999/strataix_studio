import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react'
import { api, setUnauthorizedHandler } from '../api/client'
import { endpoints } from '../api/endpoints'
import type { User } from '../api/types'

type AuthContextValue = {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  signup: (email: string, password: string) => Promise<void>
  acceptInvite: (token: string, password: string) => Promise<void>
  logout: () => Promise<void>
  /** Re-reads the signed-in user, e.g. after the workspace is renamed. */
  refreshUser: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({
  children,
  initialUser,
}: {
  children: ReactNode
  /** Test hook: skips the /auth/me bootstrap when provided. */
  initialUser?: User | null
}) {
  const [user, setUser] = useState<User | null>(initialUser ?? null)
  const [loading, setLoading] = useState(initialUser === undefined)

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null))
    return () => setUnauthorizedHandler(null)
  }, [])

  useEffect(() => {
    if (initialUser !== undefined) return

    const controller = new AbortController()
    api
      .get<{ user: User }>(endpoints.auth.me, controller.signal)
      .then((data) => setUser(data.user))
      .catch(() => {
        if (!controller.signal.aborted) setUser(null)
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [initialUser])

  const login = useCallback(async (email: string, password: string) => {
    const data = await api.post<{ user: User }>(endpoints.auth.login, { email, password })
    setUser(data.user)
  }, [])

  const signup = useCallback(async (email: string, password: string) => {
    const data = await api.post<{ user: User }>(endpoints.auth.signup, { email, password })
    setUser(data.user)
  }, [])

  const acceptInvite = useCallback(async (token: string, password: string) => {
    const data = await api.post<{ user: User }>(endpoints.invites.accept(token), { password })
    setUser(data.user)
  }, [])

  const logout = useCallback(async () => {
    await api.post(endpoints.auth.logout)
    setUser(null)
  }, [])

  const refreshUser = useCallback(async () => {
    const data = await api.get<{ user: User }>(endpoints.auth.me)
    setUser(data.user)
  }, [])

  const value = useMemo(
    () => ({ user, loading, login, signup, acceptInvite, logout, refreshUser }),
    [user, loading, login, signup, acceptInvite, logout, refreshUser],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside <AuthProvider>')
  return context
}
