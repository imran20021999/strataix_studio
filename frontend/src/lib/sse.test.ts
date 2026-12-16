import { describe, expect, it } from 'vitest'
import { parseFrame, SseDecoder } from './sse'

describe('SseDecoder', () => {
  it('parses frames regardless of chunk boundaries', () => {
    const raw = 'event: delta\ndata: {"text":"Hi"}\n\nevent: done\ndata: {"status":"completed"}\n\n'

    for (let size = 1; size <= raw.length; size++) {
      const decoder = new SseDecoder()
      const frames = []
      for (let index = 0; index < raw.length; index += size) {
        frames.push(...decoder.push(raw.slice(index, index + size)))
      }
      frames.push(...decoder.flush())

      expect(frames).toEqual([
        { event: 'delta', data: '{"text":"Hi"}' },
        { event: 'done', data: '{"status":"completed"}' },
      ])
    }
  })

  it('accepts CRLF line endings', () => {
    const decoder = new SseDecoder()
    expect(decoder.push('event: delta\r\ndata: one\r\n\r\n')).toEqual([
      { event: 'delta', data: 'one' },
    ])
  })

  it('ignores comment lines and frames without data', () => {
    const decoder = new SseDecoder()
    expect(decoder.push(': keep-alive\n\nevent: ping\n\n')).toEqual([])
  })

  it('joins multiple data lines and defaults the event name', () => {
    const decoder = new SseDecoder()
    expect(decoder.push('data: line one\ndata: line two\n\n')).toEqual([
      { event: 'message', data: 'line one\nline two' },
    ])
  })

  it('flushes a trailing frame when the body ends without a blank line', () => {
    const decoder = new SseDecoder()
    expect(decoder.push('event: done\ndata: {"status":"completed"}')).toEqual([])
    expect(decoder.flush()).toEqual([{ event: 'done', data: '{"status":"completed"}' }])
  })

  it('parses a single frame directly', () => {
    expect(parseFrame('event: delta\ndata: spaced')).toEqual({ event: 'delta', data: 'spaced' })
    expect(parseFrame(': only a comment')).toBeNull()
  })
})
