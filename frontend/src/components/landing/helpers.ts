import type { CSSProperties, PointerEvent } from 'react'

/** Delay step for an entrance animation, as a CSS custom property. */
export function staggerStyle(index: number): CSSProperties {
  return { '--i': index } as CSSProperties
}

/** Moves a card's hover spotlight to the pointer. */
export function trackPointer(event: PointerEvent<HTMLElement>) {
  const rect = event.currentTarget.getBoundingClientRect()
  event.currentTarget.style.setProperty('--mx', `${event.clientX - rect.left}px`)
  event.currentTarget.style.setProperty('--my', `${event.clientY - rect.top}px`)
}
