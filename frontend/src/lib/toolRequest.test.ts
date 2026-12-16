import { describe, expect, it } from 'vitest'
import { bodyToText, headersToText, parseRequest } from './toolRequest'

describe('parseRequest', () => {
  it('reads headers as Name: value lines and ignores blank lines', () => {
    const result = parseRequest('Authorization: Bearer abc\n\nAccept: application/json', '')

    expect(result).toEqual({
      ok: true,
      value: {
        headers: { Authorization: 'Bearer abc', Accept: 'application/json' },
        body: {},
      },
    })
  })

  it('keeps colons inside a header value', () => {
    const result = parseRequest('X-Callback: https://example.com/hook', '')

    expect(result.ok && result.value.headers).toEqual({ 'X-Callback': 'https://example.com/hook' })
  })

  it('rejects a header line without a name', () => {
    expect(parseRequest('just-a-value', '')).toEqual({
      ok: false,
      errors: { headers: 'Write each header as Name: value.' },
    })
  })

  it('rejects a body that is not a JSON object', () => {
    expect(parseRequest('', '[1, 2]')).toEqual({
      ok: false,
      errors: { body: 'The body must be a JSON object.' },
    })
  })

  it('rejects a body that is not JSON', () => {
    expect(parseRequest('', '{oops')).toEqual({
      ok: false,
      errors: { body: 'The body is not valid JSON.' },
    })
  })
})

describe('headersToText and bodyToText', () => {
  it('round-trips headers and an empty body', () => {
    expect(headersToText({ Accept: 'application/json' })).toBe('Accept: application/json')
    expect(bodyToText({})).toBe('')
  })

  it('pretty prints a saved body', () => {
    expect(bodyToText({ id: '{order_id}' })).toBe('{\n  "id": "{order_id}"\n}')
  })
})
