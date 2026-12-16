import { useAuth } from '../auth/AuthContext'
import { type Action, can } from './permissions'

/** Whether the signed-in user's role allows an action. */
export function usePermission(action: Action): boolean {
  const { user } = useAuth()
  return can(user?.role, action)
}
