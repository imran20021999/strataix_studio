import { api } from '../api/client'
import { endpoints } from '../api/endpoints'
import type { Connection, ConnectionPage } from '../api/types'

/** Every connection in the workspace. There are few, so pages are followed to the end. */
export async function loadConnections(signal?: AbortSignal): Promise<Connection[]> {
  const all: Connection[] = []
  let cursor: string | null = null
  do {
    const page: ConnectionPage = await api.get<ConnectionPage>(
      endpoints.connections.list({ limit: 100, cursor }),
      signal,
    )
    all.push(...page.connections)
    cursor = page.nextCursor
  } while (cursor)
  return all
}
