import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { SpinnerIcon } from '../components/ui/icons'
import { useAuth } from './AuthContext'

export function Splash() {
  return (
    <div className="splash" role="status" aria-label="Loading">
      <span className="splash__mark">
        <SpinnerIcon size={22} />
      </span>
    </div>
  )
}

/** Paths that are safe to return to after login (blocks //evil.com open redirects). */
export function safeNext(value: string | null | undefined): string {
  if (value?.startsWith('/') && !value.startsWith('//')) return value
  return '/studio'
}

export function RequireAuth() {
  const { user, loading } = useAuth()
  const location = useLocation()

  if (loading) return <Splash />
  if (!user) {
    const next = encodeURIComponent(`${location.pathname}${location.search}`)
    return <Navigate to={`/login?next=${next}`} replace />
  }
  return <Outlet />
}

export function PublicOnly() {
  const { user, loading } = useAuth()
  if (loading) return <Splash />
  if (user) return <Navigate to="/studio" replace />
  return <Outlet />
}

/** Owner-only pages. The server enforces it; this keeps others from landing on a dead page. */
export function RequireOwner() {
  const { user, loading } = useAuth()
  if (loading) return <Splash />
  if (user?.role !== 'owner') return <Navigate to="/studio" replace />
  return <Outlet />
}
