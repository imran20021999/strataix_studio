/** Turning what is typed into one argument of an MCP tool call, and back. */

type Arguments = Record<string, unknown>

function parseJson(text: string): unknown {
  try {
    return JSON.parse(text)
  } catch {
    return text
  }
}

/** The value for an argument of the given JSON type; an empty box leaves it unset (undefined). */
export function parseArgument(type: string, text: string): unknown {
  if (text.trim() === '') return undefined
  if (type === 'string') return text
  if (type === 'integer' || type === 'number') {
    const number = Number(text)
    return Number.isFinite(number) ? number : text
  }
  if (type === 'boolean') return text === 'true' ? true : text === 'false' ? false : text
  return parseJson(text)
}

/** How a saved argument value is shown in its box. */
export function argumentText(value: unknown): string {
  if (value === undefined || value === null) return ''
  return typeof value === 'string' ? value : JSON.stringify(value)
}

/** A copy of the arguments with one set, or removed when it is unset. */
export function withArgument(current: Arguments, name: string, value: unknown): Arguments {
  const next = { ...current }
  if (value === undefined) delete next[name]
  else next[name] = value
  return next
}

export type JsonObject = { ok: true; value: Arguments } | { ok: false }

/** Arguments typed as one JSON object, for a server whose tools could not be listed. */
export function parseArgumentsJson(text: string): JsonObject {
  if (text.trim() === '') return { ok: true, value: {} }
  const parsed = parseJson(text)
  const valid = typeof parsed === 'object' && parsed !== null && !Array.isArray(parsed)
  return valid ? { ok: true, value: parsed as Arguments } : { ok: false }
}
