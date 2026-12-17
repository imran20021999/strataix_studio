import { type CSSProperties, type PointerEvent, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useTheme } from '../../theme/useTheme'
import { MoonIcon, SunIcon } from '../ui/icons'
import { NAV_LINKS, PROVIDERS } from './content'
import { HeroMock } from './HeroMock'
import { staggerStyle } from './helpers'

/** Thin bar at the top of the page that fills as the visitor scrolls. */
export function ScrollProgress() {
  const [bar, setBar] = useState<HTMLDivElement | null>(null)
  useEffect(() => {
    if (!bar) return
    let frame = 0
    const update = () => {
      frame = 0
      const max = document.documentElement.scrollHeight - window.innerHeight
      bar.style.setProperty('--p', String(max > 0 ? Math.min(1, window.scrollY / max) : 0))
    }
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(update)
    }
    update()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      window.removeEventListener('scroll', onScroll)
      cancelAnimationFrame(frame)
    }
  }, [bar])
  return <div className="landing__progress" ref={setBar} aria-hidden="true" />
}

/** Splits a line into words that rise in one after another. */
function Words({ text, start }: { text: string; start: number }) {
  return text.split(' ').map((word, i) => (
    <span
      className="landing__word"
      style={{ '--w': start + i } as CSSProperties}
      key={`${start}-${word}`}
    >
      {word}{' '}
    </span>
  ))
}

export function LandingHeader() {
  const { theme, toggle } = useTheme()
  const [scrolled, setScrolled] = useState(false)
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])
  return (
    <header className={`landing__top${scrolled ? ' is-scrolled' : ''}`}>
      <Link className="auth__lockup" to="/" aria-label="Strataix AI Studio home">
        <img
          src={theme === 'dark' ? '/brand/wordmark-light.png' : '/brand/wordmark-dark.png'}
          alt="Strataix"
          width={157}
          height={20}
        />
        <span className="auth__product">AI Studio</span>
      </Link>
      <nav className="landing__sections" aria-label="Sections">
        {NAV_LINKS.map((link) => (
          <a key={link.href} className="landing__link" href={link.href}>
            {link.label}
          </a>
        ))}
      </nav>
      <nav className="landing__nav" aria-label="Account">
        <Link className="landing__link" to="/login">
          Sign in
        </Link>
        <Link className="btn-primary landing__cta--small" to="/signup">
          Create an account
        </Link>
        <button
          type="button"
          className="icon-btn"
          onClick={toggle}
          aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
          aria-pressed={theme === 'light'}
        >
          {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
        </button>
      </nav>
    </header>
  )
}

/** Feeds the pointer position (-1 to 1) to CSS so hero layers can drift with it. */
function trackHero(event: PointerEvent<HTMLElement>) {
  const rect = event.currentTarget.getBoundingClientRect()
  const x = ((event.clientX - rect.left) / rect.width - 0.5) * 2
  const y = ((event.clientY - rect.top) / rect.height - 0.5) * 2
  event.currentTarget.style.setProperty('--px', x.toFixed(3))
  event.currentTarget.style.setProperty('--py', y.toFixed(3))
}

export function Hero() {
  return (
    <section className="landing__hero" aria-labelledby="landing-title" onPointerMove={trackHero}>
      <div className="landing__hero-copy">
        <p className="landing__badge">
          <span className="landing__badge-dot" /> Visual agent builder · 5 model providers
        </p>
        <h1 className="landing__title" id="landing-title">
          <Words text="Build agents." start={0} />
          <br />
          <Words text="Run them as" start={2} />
          <span className="landing__word" style={{ '--w': 5 } as CSSProperties}>
            <span className="auth-aside__accent">flows</span>.
          </span>
        </h1>
        <p className="landing__lede">
          A visual workspace for composing model-backed agents and MCP tools into flows you can
          publish, run and read back step by step.
        </p>
        <div className="landing__actions">
          <Link className="btn-primary" to="/signup">
            Create an account <span aria-hidden="true">→</span>
          </Link>
          <Link className="landing__link" to="/login">
            Sign in
          </Link>
        </div>
      </div>
      <HeroMock />
      <p className="landing__providers-label">Works with</p>
      <ul className="landing__providers" aria-label="Supported model providers">
        {PROVIDERS.map((name) => (
          <li key={name} style={staggerStyle(PROVIDERS.indexOf(name))}>
            {name}
          </li>
        ))}
      </ul>
    </section>
  )
}
