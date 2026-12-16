import { describe, expect, it } from 'vitest'
import { argumentText, parseArgument, parseArgumentsJson, withArgument } from './mcpArguments'

describe('parseArgument', () => {
  it('leaves an empty box unset', () => {
    expect(parseArgument('string', '')).toBeUndefined()
    expect(parseArgument('integer', '  ')).toBeUndefined()
  })

  it('keeps text, and reads numbers and booleans', () => {
    expect(parseArgument('string', ' hi ')).toBe(' hi ')
    expect(parseArgument('integer', '5')).toBe(5)
    expect(parseArgument('number', '2.5')).toBe(2.5)
    expect(parseArgument('boolean', 'true')).toBe(true)
  })

  it('keeps what cannot be read yet as typed, so a placeholder survives', () => {
    expect(parseArgument('integer', '{{nodes.ask}}')).toBe('{{nodes.ask}}')
    expect(parseArgument('boolean', 'tr')).toBe('tr')
  })

  it('reads objects and lists as JSON while they are valid', () => {
    expect(parseArgument('object', '{"a":1}')).toEqual({ a: 1 })
    expect(parseArgument('array', '[1,2]')).toEqual([1, 2])
    expect(parseArgument('array', '[1,')).toBe('[1,')
  })
})

describe('argumentText', () => {
  it('shows strings as they are and other values as JSON', () => {
    expect(argumentText('x')).toBe('x')
    expect(argumentText(5)).toBe('5')
    expect(argumentText({ a: 1 })).toBe('{"a":1}')
    expect(argumentText(undefined)).toBe('')
  })
})

describe('withArgument', () => {
  it('sets and removes one argument without touching the original', () => {
    const start = { a: 1, b: 2 }

    expect(withArgument(start, 'a', 9)).toEqual({ a: 9, b: 2 })
    expect(withArgument(start, 'b', undefined)).toEqual({ a: 1 })
    expect(start).toEqual({ a: 1, b: 2 })
  })
})

describe('parseArgumentsJson', () => {
  it('accepts an object or nothing, and refuses anything else', () => {
    expect(parseArgumentsJson('')).toEqual({ ok: true, value: {} })
    expect(parseArgumentsJson('{"a":1}')).toEqual({ ok: true, value: { a: 1 } })
    expect(parseArgumentsJson('[1]')).toEqual({ ok: false })
    expect(parseArgumentsJson('nope')).toEqual({ ok: false })
  })
})
