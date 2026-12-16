import { afterEach, describe, expect, it, vi } from 'vitest'
import type { SseFrame } from '../lib/sse'
import { ApiError, api, setUnauthorizedHandler } from './client'

function stubFetch(status: number) {
  const mock = vi.fn(async () => ({
    ok: status >= 200 && status < 300,
    status,
    text: async () => '',
  }))
  vi.stubGlobal('fetch', mock)
  return mock
}

function stubStreamResponse(chunks: string[], status = 200) {
  const encoder = new TextEncoder()
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
  const mock = vi.fn(async (_url: string, _init?: RequestInit) => new Response(stream, { status }))
  vi.stubGlobal('fetch', mock)
  return mock
}

afterEach(() => {
  vi.unstubAllGlobals()
  setUnauthorizedHandler(null)
})

describe('api client unauthorized handling', () => {
  it('notifies the session listener on a protected 401', async () => {
    stubFetch(401)
    const handler = vi.fn()
    setUnauthorizedHandler(handler)

    await expect(api.get('/agents')).rejects.toThrow()

    expect(handler).toHaveBeenCalledTimes(1)
  })

  it('does not notify for login or bootstrap 401s', async () => {
    stubFetch(401)
    const handler = vi.fn()
    setUnauthorizedHandler(handler)

    await expect(api.post('/auth/login', {})).rejects.toThrow()
    await expect(api.get('/auth/me')).rejects.toThrow()

    expect(handler).not.toHaveBeenCalled()
  })

  it('stays quiet on success', async () => {
    stubFetch(200)
    const handler = vi.fn()
    setUnauthorizedHandler(handler)

    await api.get('/agents')

    expect(handler).not.toHaveBeenCalled()
  })
})

describe('api.stream', () => {
  it('parses SSE frames from a chunked response body', async () => {
    const fetchMock = stubStreamResponse([
      'event: start\ndata: {"runId":"r1"}\n\n',
      'event: del',
      'ta\ndata: {"text":"Hel"}\n\nevent: delta\ndata: {"text":"lo"}\n\n',
      'event: done\ndata: {"status":"completed"}\n\n',
    ])
    const frames: SseFrame[] = []

    await api.stream('/agents/a/run', { prompt: 'hi' }, { onEvent: (f) => frames.push(f) })

    expect(frames).toEqual([
      { event: 'start', data: '{"runId":"r1"}' },
      { event: 'delta', data: '{"text":"Hel"}' },
      { event: 'delta', data: '{"text":"lo"}' },
      { event: 'done', data: '{"status":"completed"}' },
    ])
    const [, init] = fetchMock.mock.calls[0]
    expect(init).toMatchObject({
      method: 'POST',
      credentials: 'include',
      headers: { Accept: 'text/event-stream', 'Content-Type': 'application/json' },
      body: JSON.stringify({ prompt: 'hi' }),
    })
  })

  it('keeps multibyte characters intact across chunk boundaries', async () => {
    const bytes = new TextEncoder().encode('data: {"text":"héllo"}\n\n')
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        // Byte 17 falls inside the two-byte "é" sequence.
        controller.enqueue(bytes.slice(0, 17))
        controller.enqueue(bytes.slice(17))
        controller.close()
      },
    })
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(stream, { status: 200 })),
    )

    const frames: SseFrame[] = []
    await api.stream('/agents/a/run', {}, { onEvent: (f) => frames.push(f) })

    expect(frames).toEqual([{ event: 'message', data: '{"text":"héllo"}' }])
  })

  it('throws the API envelope on a non-2xx response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          new Response(
            JSON.stringify({
              error: { code: 'LIVE_RUN_DISABLED', message: 'No key on the server.' },
            }),
            { status: 400 },
          ),
      ),
    )

    await expect(api.stream('/agents/a/run', {}, { onEvent: () => {} })).rejects.toMatchObject({
      status: 400,
      code: 'LIVE_RUN_DISABLED',
      message: 'No key on the server.',
    })
  })

  it('notifies the session listener on a streaming 401', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          new Response(
            JSON.stringify({ error: { code: 'UNAUTHENTICATED', message: 'Sign in.' } }),
            {
              status: 401,
            },
          ),
      ),
    )
    const handler = vi.fn()
    setUnauthorizedHandler(handler)

    await expect(api.stream('/agents/a/run', {}, { onEvent: () => {} })).rejects.toBeInstanceOf(
      ApiError,
    )
    expect(handler).toHaveBeenCalledTimes(1)
  })

  it('propagates abort as an AbortError', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url: string, init?: RequestInit) =>
          new Promise<Response>((_resolve, reject) => {
            init?.signal?.addEventListener('abort', () => {
              reject(new DOMException('The operation was aborted.', 'AbortError'))
            })
          }),
      ),
    )
    const controller = new AbortController()
    const pending = api.stream(
      '/agents/a/run',
      {},
      { signal: controller.signal, onEvent: () => {} },
    )

    controller.abort()

    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  })
})
