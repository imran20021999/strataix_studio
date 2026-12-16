import { SseDecoder, type SseFrame } from '../lib/sse'
import { API_BASE } from './endpoints'

type UnauthorizedHandler = () => void

let unauthorizedHandler: UnauthorizedHandler | null = null

/** Register a session-expiry listener (used by AuthProvider to sign the user out). */
export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler
}

const SESSION_EXEMPT_PATHS = ['/auth/login', '/auth/signup', '/auth/me']

function isSessionExempt(path: string): boolean {
  return SESSION_EXEMPT_PATHS.some((exempt) => path === exempt || path.startsWith(`${exempt}?`))
}

export type ApiErrorBody = {
  error: {
    code: string
    message: string
    fields?: Record<string, string>
  }
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly fields?: Record<string, string>

  constructor(status: number, body: Partial<ApiErrorBody> | null) {
    const error = body?.error
    super(error?.message ?? (status === 0 ? 'Cannot reach the server.' : 'Request failed.'))
    this.name = 'ApiError'
    this.status = status
    this.code = error?.code ?? 'UNKNOWN'
    this.fields = error?.fields
  }
}

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  body?: unknown
  signal?: AbortSignal
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, signal } = options

  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      credentials: 'include',
      // A FormData body sets its own multipart Content-Type (with the boundary).
      headers:
        body === undefined || body instanceof FormData
          ? undefined
          : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
      signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, null)
  }

  if (response.status === 204) return undefined as T

  const text = await response.text()
  let data: unknown = null
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = null
    }
  }

  if (!response.ok) {
    if (response.status === 401 && !isSessionExempt(path)) {
      unauthorizedHandler?.()
    }
    throw new ApiError(response.status, data as Partial<ApiErrorBody> | null)
  }

  return data as T
}

export type StreamHandlers = {
  signal?: AbortSignal
  onEvent: (frame: SseFrame) => void
}

async function stream(path: string, body: unknown, handlers: StreamHandlers): Promise<void> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify(body),
      signal: handlers.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, null)
  }

  if (!response.ok) {
    const text = await response.text()
    let data: unknown = null
    if (text) {
      try {
        data = JSON.parse(text)
      } catch {
        data = null
      }
    }
    if (response.status === 401 && !isSessionExempt(path)) {
      unauthorizedHandler?.()
    }
    throw new ApiError(response.status, data as Partial<ApiErrorBody> | null)
  }

  if (!response.body) throw new ApiError(0, null)

  const reader = response.body.getReader()
  const textDecoder = new TextDecoder()
  const sse = new SseDecoder()
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      // stream: true keeps multibyte characters intact across chunk boundaries.
      for (const frame of sse.push(textDecoder.decode(value, { stream: true }))) {
        handlers.onEvent(frame)
      }
    }
    for (const frame of sse.flush()) handlers.onEvent(frame)
  } finally {
    reader.releaseLock()
  }
}

/** One stored run event: the server's number for it, its type and its decoded data. */
export type WatchEvent = { id: number; type: string; data: unknown }

export type WatchHandlers = {
  onEvent: (event: WatchEvent) => void
  /** `done`: the stream finished normally. `closed`: the server ended or refused it. */
  onEnd: (reason: 'done' | 'closed') => void
}

/**
 * Follows a run's event stream. The browser reconnects by itself and sends `Last-Event-ID`, so a
 * dropped connection resumes where it stopped. Returns a function that closes the stream.
 */
function watch(path: string, types: readonly string[], handlers: WatchHandlers): () => void {
  const source = new EventSource(`${API_BASE}${path}`, { withCredentials: true })
  let ended = false

  const end = (reason: 'done' | 'closed') => {
    if (ended) return
    ended = true
    source.close()
    handlers.onEnd(reason)
  }

  for (const type of types) {
    source.addEventListener(type, (message) => {
      const frame = message as MessageEvent<string>
      let data: unknown = null
      try {
        data = JSON.parse(frame.data)
      } catch {
        data = null
      }
      handlers.onEvent({ id: Number(frame.lastEventId), type, data })
      if (type === 'done') end('done')
    })
  }
  // While the browser is retrying, readyState is CONNECTING; CLOSED means it gave up for good
  // (a 204 for a run with nothing newer, a sign-in problem or too many open streams).
  source.onerror = () => {
    if (source.readyState === EventSource.CLOSED) end('closed')
  }

  return () => {
    ended = true
    source.close()
  }
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => request<T>(path, { signal }),
  post: <T>(path: string, body?: unknown, signal?: AbortSignal) =>
    request<T>(path, { method: 'POST', body, signal }),
  patch: <T>(path: string, body?: unknown, signal?: AbortSignal) =>
    request<T>(path, { method: 'PATCH', body, signal }),
  delete: <T>(path: string, signal?: AbortSignal) => request<T>(path, { method: 'DELETE', signal }),
  upload: <T>(path: string, form: FormData, signal?: AbortSignal) =>
    request<T>(path, { method: 'POST', body: form, signal }),
  stream,
  watch,
}

export function apiErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return 'Something went wrong.'
}
