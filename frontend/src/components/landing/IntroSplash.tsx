import { useEffect, useState } from 'react'
import { useTheme } from '../../theme/useTheme'

const SEEN_KEY = 'sx-intro-seen'
const DURATION_MS = 2200

/** True when the intro should play: once per browser session, never with reduced motion. */
function shouldPlay(): boolean {
  try {
    if (sessionStorage.getItem(SEEN_KEY)) return false
  } catch {
    return false
  }
  if (typeof window.matchMedia === 'function') {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return false
  }
  return true
}

/** Full-screen Strataix brand animation shown before the landing page, then removed. */
export default function IntroSplash() {
  const { theme } = useTheme()
  const [active, setActive] = useState(shouldPlay)

  useEffect(() => {
    if (!active) return
    try {
      sessionStorage.setItem(SEEN_KEY, '1')
    } catch {
      // Storage may be blocked; the intro then simply plays again next visit.
    }
    const timer = window.setTimeout(() => setActive(false), DURATION_MS)
    return () => window.clearTimeout(timer)
  }, [active])

  if (!active) return null
  return (
    <div className="intro" aria-hidden="true" onClick={() => setActive(false)}>
      <div className="intro__brand">
        <img
          className="intro__word"
          src={theme === 'dark' ? '/brand/wordmark-light.png' : '/brand/wordmark-dark.png'}
          alt=""
          width={157}
          height={20}
        />
        <span className="intro__product">AI Studio</span>
      </div>
      <span className="intro__bar" />
    </div>
  )
}
