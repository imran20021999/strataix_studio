/**
 * Incremental Server-Sent Events parser.
 *
 * Transport concerns live in `api/client.ts`; this module is pure so the framing
 * rules can be tested without a network or a browser stream.
 */
export type SseFrame = { event: string; data: string }

const FRAME_BOUNDARY = /\r?\n\r?\n/

export class SseDecoder {
  private buffer = ''

  /** Feed decoded text; returns every complete frame it unlocks. */
  push(chunk: string): SseFrame[] {
    this.buffer += chunk
    const frames: SseFrame[] = []
    for (;;) {
      const match = FRAME_BOUNDARY.exec(this.buffer)
      if (!match) break
      const raw = this.buffer.slice(0, match.index)
      this.buffer = this.buffer.slice(match.index + match[0].length)
      const frame = parseFrame(raw)
      if (frame) frames.push(frame)
    }
    return frames
  }

  /** Flush a final frame when the body ends without a trailing blank line. */
  flush(): SseFrame[] {
    const raw = this.buffer
    this.buffer = ''
    const frame = parseFrame(raw)
    return frame ? [frame] : []
  }
}

/** Parse one SSE block; returns null for comments and frames without data. */
export function parseFrame(raw: string): SseFrame | null {
  let event = 'message'
  const data: string[] = []

  for (const line of raw.split(/\r?\n/)) {
    if (!line || line.startsWith(':')) continue
    const colon = line.indexOf(':')
    const field = colon === -1 ? line : line.slice(0, colon)
    let value = colon === -1 ? '' : line.slice(colon + 1)
    if (value.startsWith(' ')) value = value.slice(1)
    if (field === 'event') event = value
    else if (field === 'data') data.push(value)
  }

  return data.length > 0 ? { event, data: data.join('\n') } : null
}
