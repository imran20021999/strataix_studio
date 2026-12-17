import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'

/** Scrolls to the element named by the URL hash once the page has rendered (e.g. `/#faq` on first load). */
export function useHashScroll() {
  const { hash } = useLocation()
  useEffect(() => {
    if (!hash) return
    const frame = requestAnimationFrame(() => {
      document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView()
    })
    return () => cancelAnimationFrame(frame)
  }, [hash])
}
