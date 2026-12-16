import type { Role } from '../api/types'

/** Mirrors `backend/app/services/permissions.py`. The server enforces it; the UI only hides. */
export type Action = 'build' | 'manage'

const ALLOWED: Record<Action, readonly Role[]> = {
  build: ['owner', 'member'],
  manage: ['owner'],
}

export function can(role: Role | undefined, action: Action): boolean {
  return role !== undefined && ALLOWED[action].includes(role)
}
