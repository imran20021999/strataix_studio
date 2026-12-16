import { useEffect, useState } from 'react'
import { FALLBACK_PROVIDERS } from '../../shared/constants'
import { api } from '../api/client'
import { endpoints } from '../api/endpoints'
import type { Agent, Connection, ProviderInfo, ProviderList } from '../api/types'
import { loadConnections } from '../lib/connections'

export type WorkspaceData = {
  agents: Agent[]
  connections: Connection[]
  providers: ProviderInfo[]
  /** False until the agents and connections have arrived. */
  ready: boolean
}

const AGENT_PAGE = 100

/** What a step can pick from: the workspace's agents, model keys, MCP servers and models. */
export function useWorkspace(): WorkspaceData {
  const [data, setData] = useState<WorkspaceData>({
    agents: [],
    connections: [],
    providers: FALLBACK_PROVIDERS,
    ready: false,
  })

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    Promise.all([
      api.get<{ agents: Agent[] }>(endpoints.agents.list({ limit: AGENT_PAGE }), signal),
      loadConnections(signal),
      api.get<ProviderList>(endpoints.providers.list, signal).catch(() => null),
    ])
      .then(([agentData, connections, providerData]) => {
        setData({
          agents: agentData.agents,
          connections,
          providers: providerData?.providers ?? FALLBACK_PROVIDERS,
          ready: true,
        })
      })
      .catch(() => {
        if (!signal.aborted) setData((current) => ({ ...current, ready: true }))
      })
    return () => controller.abort()
  }, [])

  return data
}
