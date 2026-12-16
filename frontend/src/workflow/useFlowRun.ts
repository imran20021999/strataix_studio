import { useCallback, useEffect, useRef, useState } from 'react'
import { api, apiErrorMessage } from '../api/client'
import { endpoints } from '../api/endpoints'
import type { FlowRun, FlowRunItem, FlowRunPage } from '../api/types'
import { applyEvent, EMPTY_VIEW, isFinished, nodeStates, type RunView, settle } from './runView'

export const EVENT_TYPES = [
  'start',
  'status',
  'node:start',
  'node:end',
  'message',
  'tool:start',
  'tool:end',
  'usage',
  'done',
] as const

const HISTORY_PAGE = 10

/** The run being shown: its id, what it was given and which version it ran. */
export type Watched = { id: string; input: string; version: number | null }

/** Starting, following, cancelling and replaying runs of one flow. */
export function useFlowRun(flowId: string) {
  const [watched, setWatched] = useState<Watched | null>(null)
  const [view, setView] = useState<RunView>(EMPTY_VIEW)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [history, setHistory] = useState<FlowRunItem[]>([])
  const [nextCursor, setNextCursor] = useState<string | null>(null)
  const latest = useRef(flowId)
  latest.current = flowId

  const loadHistory = useCallback(async () => {
    try {
      const page = await api.get<FlowRunPage>(endpoints.flows.runs(flowId, { limit: HISTORY_PAGE }))
      setHistory(page.runs)
      setNextCursor(page.nextCursor)
    } catch {
      /* the list is a convenience; a failed read should not hide the run itself */
    }
  }, [flowId])

  const loadMore = useCallback(async () => {
    if (!nextCursor) return
    try {
      const page = await api.get<FlowRunPage>(
        endpoints.flows.runs(flowId, { limit: HISTORY_PAGE, cursor: nextCursor }),
      )
      setHistory((current) => [...current, ...page.runs])
      setNextCursor(page.nextCursor)
    } catch (failure) {
      setError(apiErrorMessage(failure))
    }
  }, [flowId, nextCursor])

  useEffect(() => {
    setWatched(null)
    setView(EMPTY_VIEW)
    setError(null)
    void loadHistory()
  }, [loadHistory])

  const runId = watched?.id
  useEffect(() => {
    if (!runId) return
    setView(EMPTY_VIEW)
    // The stored record has the whole output and the totals, and is the only answer when the
    // stream was refused or had nothing newer to send.
    const settleFromRecord = () => {
      api
        .get<{ run: FlowRun }>(endpoints.runs.detail(runId))
        .then(({ run }) => setView((current) => settle(current, run)))
        .catch((failure) => setError(apiErrorMessage(failure)))
        .finally(() => void loadHistory())
    }
    return api.watch(endpoints.runs.events(runId), EVENT_TYPES, {
      onEvent: (event) => setView((current) => applyEvent(current, event)),
      onEnd: settleFromRecord,
    })
  }, [runId, loadHistory])

  const start = useCallback(
    async (input: string, version: number | null) => {
      setStarting(true)
      setError(null)
      try {
        const { run } = await api.post<{ run: FlowRun }>(endpoints.flows.runs(flowId), { input })
        setWatched({ id: run.id, input: run.input, version })
        void loadHistory()
      } catch (failure) {
        setError(apiErrorMessage(failure))
      } finally {
        setStarting(false)
      }
    },
    [flowId, loadHistory],
  )

  const cancel = useCallback(async () => {
    if (!runId) return
    try {
      await api.post(endpoints.runs.cancel(runId))
    } catch (failure) {
      setError(apiErrorMessage(failure))
    }
  }, [runId])

  const open = useCallback(
    (run: FlowRunItem) => setWatched({ id: run.id, input: run.input, version: run.version }),
    [],
  )

  const clear = useCallback(() => {
    setWatched(null)
    setView(EMPTY_VIEW)
  }, [])

  return {
    watched,
    view,
    running: watched !== null && !isFinished(view.status),
    states: nodeStates(view),
    starting,
    error,
    history,
    hasMore: nextCursor !== null,
    start,
    cancel,
    open,
    clear,
    loadMore,
  }
}
