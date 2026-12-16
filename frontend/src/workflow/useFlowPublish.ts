import { useCallback, useEffect, useState } from 'react'
import type { Graph } from '../../shared/graph'
import { api, apiErrorMessage } from '../api/client'
import { endpoints } from '../api/endpoints'
import type { FlowVersion, PublishedFlow } from '../api/types'
import { matchesPublished, toFlowDocument } from './flowDocument'
import { type GraphIssue, validateFlow, type Workspace } from './validate'

/** `none`: never published. `current`: the canvas matches it. `changed`: the canvas has moved on. */
export type PublishState = 'loading' | 'none' | 'current' | 'changed'

/** Publishing a flow, and whether the canvas still matches what is published. */
export function useFlowPublish({
  id,
  graph,
  workspace,
  dirty,
  save,
}: {
  id: string
  graph: Graph
  workspace: Workspace
  dirty: boolean
  save: () => Promise<boolean>
}) {
  const [published, setPublished] = useState<PublishedFlow | null>(null)
  const [publishing, setPublishing] = useState(false)
  const [issues, setIssues] = useState<GraphIssue[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    setPublished(null)
    api
      .get<PublishedFlow>(endpoints.flows.published(id), controller.signal)
      .then(setPublished)
      .catch((failure) => {
        if (failure instanceof DOMException && failure.name === 'AbortError') return
        setPublished({ version: null, flow: null })
        setError(apiErrorMessage(failure))
      })
    return () => controller.abort()
  }, [id])

  const publish = useCallback(async () => {
    if (publishing) return
    const found = validateFlow(graph, workspace)
    setIssues(found)
    setError(null)
    if (found.length > 0) return
    setPublishing(true)
    try {
      // The version is published from what is on the canvas, so save the same thing first.
      if (dirty && !(await save())) return
      const flow = toFlowDocument(graph)
      const { version } = await api.post<{ version: FlowVersion }>(endpoints.flows.publish(id), {
        flow,
      })
      setPublished({ version, flow })
    } catch (failure) {
      setError(apiErrorMessage(failure))
    } finally {
      setPublishing(false)
    }
  }, [id, graph, workspace, dirty, save, publishing])

  let state: PublishState = 'loading'
  if (published) {
    if (!published.version) state = 'none'
    else state = matchesPublished(graph, published.flow) ? 'current' : 'changed'
  }

  return {
    state,
    version: published?.version ?? null,
    publishing,
    publish,
    issues,
    clearIssues: () => setIssues([]),
    error,
  }
}
