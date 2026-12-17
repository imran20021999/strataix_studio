import { act, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import IntroSplash from './IntroSplash'

describe('IntroSplash', () => {
  beforeEach(() => {
    sessionStorage.clear()
    vi.useFakeTimers()
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('plays once, then removes itself and is not shown again this session', () => {
    const { container, unmount } = render(<IntroSplash />)
    expect(container.querySelector('.intro')).toBeInTheDocument()
    act(() => {
      vi.advanceTimersByTime(2300)
    })
    expect(container.querySelector('.intro')).not.toBeInTheDocument()
    unmount()
    expect(render(<IntroSplash />).container.querySelector('.intro')).toBeNull()
  })

  it('is skipped when the user prefers reduced motion', () => {
    vi.stubGlobal('matchMedia', () => ({ matches: true }))
    expect(render(<IntroSplash />).container.querySelector('.intro')).toBeNull()
  })
})
