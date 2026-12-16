import type { ToolMethod } from '../api/types'

export const TOOL_METHODS: ToolMethod[] = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE']

/** Stands in for a saved header value. Sending it back keeps the stored value. */
export const SECRET_MASK = '********'

export type ParsedRequest = {
  headers: Record<string, string>
  body: Record<string, unknown>
}

export type ParseResult =
  | { ok: true; value: ParsedRequest }
  | { ok: false; errors: Record<string, string> }

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

/** Headers as editable text: one `Name: value` per line. */
export function headersToText(headers: Record<string, string>): string {
  return Object.entries(headers)
    .map(([name, value]) => `${name}: ${value}`)
    .join('\n')
}

/** The body as editable JSON. An empty body is an empty string, not `{}`. */
export function bodyToText(body: Record<string, unknown>): string {
  return Object.keys(body).length > 0 ? JSON.stringify(body, null, 2) : ''
}

/** Turn the editable header and body text into the request fields the API expects. */
export function parseRequest(headersText: string, bodyText: string): ParseResult {
  const errors: Record<string, string> = {}
  const headers: Record<string, string> = {}
  for (const line of headersText.split('\n')) {
    const trimmed = line.trim()
    if (!trimmed) continue
    const colon = trimmed.indexOf(':')
    if (colon <= 0) {
      errors.headers = 'Write each header as Name: value.'
      break
    }
    headers[trimmed.slice(0, colon).trim()] = trimmed.slice(colon + 1).trim()
  }

  let body: Record<string, unknown> = {}
  if (bodyText.trim()) {
    try {
      const parsed: unknown = JSON.parse(bodyText)
      if (isRecord(parsed)) body = parsed
      else errors.body = 'The body must be a JSON object.'
    } catch {
      errors.body = 'The body is not valid JSON.'
    }
  }

  if (Object.keys(errors).length > 0) return { ok: false, errors }
  return { ok: true, value: { headers, body } }
}
