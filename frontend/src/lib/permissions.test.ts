import { describe, expect, it } from 'vitest'
import { can } from './permissions'

describe('can', () => {
  it('lets owners and members build, and only owners manage', () => {
    expect(['owner', 'member', 'viewer'].map((role) => can(role as never, 'build'))).toEqual([
      true,
      true,
      false,
    ])
    expect(['owner', 'member', 'viewer'].map((role) => can(role as never, 'manage'))).toEqual([
      true,
      false,
      false,
    ])
  })

  it('allows nothing without a role', () => {
    expect(can(undefined, 'build')).toBe(false)
  })
})
