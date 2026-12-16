import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from './client'

type Listener = (message: { data: string; lastEventId: string }) => void

class FakeEventSource {
  static CONNECTING = 0
  static OPEN = 1
  static CLOSED = 2
  static last: FakeEventSource

  readyState = FakeEventSource.OPEN
  onerror: (() => void) | null = null
  closed = false
  private listeners = new Map<string, Listener>()

  constructor(
    readonly url: string,
    readonly init?: { withCredentials?: boolean },
  ) {
    FakeEventSource.last = this
  }

  addEventListener(type: string, listener: Listener) {
    this.listeners.set(type, listener)
  }

  close() {
    this.closed = true
    this.readyState = FakeEventSource.CLOSED
  }

  send(type: string, id: number, data: unknown) {
    this.listeners.get(type)?.({ data: JSON.stringify(data), lastEventId: String(id) })
  }

  fail(readyState: number) {
    this.readyState = readyState
    this.onerror?.()
  }
}

beforeEach(() => vi.stubGlobal('EventSource', FakeEventSource))
afterEach(() => vi.unstubAllGlobals())

function open() {
  const events: { id: number; type: string; data: unknown }[] = []
  const onEnd = vi.fn()
  const stop = api.watch('/runs/r1/events', ['start', 'node:start', 'done'], {
    onEvent: (event) => events.push(event),
    onEnd,
  })
  return { events, onEnd, stop, source: FakeEventSource.last }
}

describe('api.watch', () => {
  it('opens the stream with the session cookie', () => {
    const { source } = open()

    expect(source.url).toBe('/api/runs/r1/events')
    expect(source.init).toEqual({ withCredentials: true })
  })

  it('passes each event with its number and decoded data', () => {
    const { events, source } = open()

    source.send('start', 1, { attempt: 1 })
    source.send('node:start', 2, { nodeId: 'a' })

    expect(events).toEqual([
      { id: 1, type: 'start', data: { attempt: 1 } },
      { id: 2, type: 'node:start', data: { nodeId: 'a' } },
    ])
  })

  it('closes and reports done after the done event', () => {
    const { events, onEnd, source } = open()

    source.send('done', 5, { status: 'succeeded' })

    expect(events).toHaveLength(1)
    expect(source.closed).toBe(true)
    expect(onEnd).toHaveBeenCalledExactlyOnceWith('done')
  })

  it('lets the browser retry a dropped connection', () => {
    const { onEnd, source } = open()

    source.fail(FakeEventSource.CONNECTING)

    expect(onEnd).not.toHaveBeenCalled()
    expect(source.closed).toBe(false)
  })

  it('reports closed when the server refuses or ends the stream', () => {
    const { onEnd, source } = open()

    source.fail(FakeEventSource.CLOSED)

    expect(onEnd).toHaveBeenCalledExactlyOnceWith('closed')
  })

  it('says nothing more once stopped', () => {
    const { onEnd, stop, source } = open()

    stop()
    source.fail(FakeEventSource.CLOSED)

    expect(source.closed).toBe(true)
    expect(onEnd).not.toHaveBeenCalled()
  })
})
