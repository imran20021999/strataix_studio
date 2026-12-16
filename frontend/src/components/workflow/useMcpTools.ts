import { useEffect, useState } from 'react'
import { api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { McpToolInfo } from '../../api/types'

export type McpTools =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'ready'; tools: McpToolInfo[] }
  | { status: 'error'; message: string }

/** The tools a saved MCP server offers. Connects when `connectionId` is set and `enabled`. */
export function useMcpTools(connectionId: string | undefined, enabled = true): McpTools {
  const [state, setState] = useState<McpTools>({ status: 'idle' })

  useEffect(() => {
    if (!connectionId || !enabled) {
      setState({ status: 'idle' })
      return
    }
    const controller = new AbortController()
    setState({ status: 'loading' })
    api
      .get<{ tools: McpToolInfo[] }>(endpoints.connections.tools(connectionId), controller.signal)
      .then(({ tools }) => setState({ status: 'ready', tools }))
      .catch((error) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setState({ status: 'error', message: apiErrorMessage(error) })
      })
    return () => controller.abort()
  }, [connectionId, enabled])

  return state
}
