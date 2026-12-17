import { render } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useReveal } from './useReveal'

function Box() {
  const ref = useReveal<HTMLDivElement>()
  return <div ref={ref} data-testid="box" />
}

describe('useReveal', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('shows the element at once without IntersectionObserver', () => {
    vi.stubGlobal('IntersectionObserver', undefined)
    const { getByTestId } = render(<Box />)
    expect(getByTestId('box')).toHaveClass('is-visible')
  })

  it('shows the element only once it intersects', () => {
    let callback: IntersectionObserverCallback = () => {}
    const observe = vi.fn()
    const unobserve = vi.fn()
    vi.stubGlobal(
      'IntersectionObserver',
      class {
        constructor(cb: IntersectionObserverCallback) {
          callback = cb
        }
        observe = observe
        unobserve = unobserve
        disconnect = vi.fn()
      },
    )
    const { getByTestId } = render(<Box />)
    const box = getByTestId('box')
    expect(box).not.toHaveClass('is-visible')
    callback(
      [{ isIntersecting: true, target: box } as unknown as IntersectionObserverEntry],
      {} as IntersectionObserver,
    )
    expect(box).toHaveClass('is-visible')
    expect(unobserve).toHaveBeenCalledWith(box)
  })

  it('also shows sections that are already scrolled past', () => {
    let callback: IntersectionObserverCallback = () => {}
    vi.stubGlobal(
      'IntersectionObserver',
      class {
        constructor(cb: IntersectionObserverCallback) {
          callback = cb
        }
        observe = vi.fn()
        unobserve = vi.fn()
        disconnect = vi.fn()
      },
    )
    const { getByTestId } = render(<Box />)
    const box = getByTestId('box')
    callback(
      [
        {
          isIntersecting: false,
          target: box,
          boundingClientRect: { top: -400 },
        } as unknown as IntersectionObserverEntry,
      ],
      {} as IntersectionObserver,
    )
    expect(box).toHaveClass('is-visible')
  })
})
