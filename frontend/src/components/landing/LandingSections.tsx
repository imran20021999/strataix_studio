import { type CSSProperties, type PointerEvent, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useReveal } from '../../lib/useReveal'
import { useTheme } from '../../theme/useTheme'
import { MoonIcon, SunIcon } from '../ui/icons'
import { CANVAS_STEPS, CAPABILITIES, PROVIDERS, STEPS, TRACE } from './content'

/** Moves the card's hover spotlight to the pointer. */
function trackPointer(event: PointerEvent<HTMLElement>) {
  const rect = event.currentTarget.getBoundingClientRect()
  event.currentTarget.style.setProperty('--mx', `${event.clientX - rect.left}px`)
  event.currentTarget.style.setProperty('--my', `${event.clientY - rect.top}px`)
}

/** Delay step for a card's entrance, as a CSS custom property. */
function staggerStyle(index: number): CSSProperties {
  return { '--i': index } as CSSProperties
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

export function Hero() {
  return (
    <section className="landing__hero" aria-labelledby="landing-title">
      <div className="landing__orb" aria-hidden="true" />
      <p className="eyebrow">Strataix AI Studio</p>
      <h1 className="landing__title" id="landing-title">
        Build agents.
        <br />
        Run them as <span className="auth-aside__accent">flows</span>.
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
      <div className="auth-diagram landing__diagram landing__diagram--live" aria-hidden="true">
        <span className="auth-diagram__node auth-diagram__node--start">Input</span>
        <span className="auth-diagram__link" />
        <span className="auth-diagram__node">Agent</span>
        <span className="auth-diagram__link" />
        <span className="auth-diagram__node">MCP tool</span>
        <span className="auth-diagram__link" />
        <span className="auth-diagram__node auth-diagram__node--out">Output</span>
      </div>
      <RunPreview />
      <p className="landing__providers-label">Works with</p>
      <ul className="landing__providers" aria-label="Supported model providers">
        {PROVIDERS.map((name) => (
          <li key={name}>{name}</li>
        ))}
      </ul>
    </section>
  )
}

/** A static illustration of the run panel; the lines appear one by one. */
function RunPreview() {
  return (
    <div className="landing__preview" aria-hidden="true">
      <div className="landing__preview-bar">
        <span className="landing__dot" />
        <span className="landing__dot" />
        <span className="landing__dot" />
        <span className="landing__preview-title">Run · example</span>
        <span className="landing__live">live</span>
      </div>
      <ol className="landing__trace">
        {TRACE.map((line, i) => (
          <li key={line.label} style={staggerStyle(i)}>
            <span className="landing__trace-kind">{line.kind}</span>
            <span className="landing__trace-label">{line.label}</span>
            <span className="landing__trace-meta">{line.meta}</span>
          </li>
        ))}
      </ol>
    </div>
  )
}

export function HowItWorks() {
  const ref = useReveal<HTMLElement>()
  return (
    <section ref={ref} className="landing__reveal landing__section" aria-labelledby="how-title">
      <p className="eyebrow">How it works</p>
      <h2 className="landing__h2" id="how-title">
        From prompt to a published run
      </h2>
      <ol className="landing__grid landing__grid--3">
        {STEPS.map((step, i) => (
          <li
            className="landing__card"
            onPointerMove={trackPointer}
            key={step.index}
            style={staggerStyle(i)}
          >
            <span className="auth-features__index">{step.index}</span>
            <h3 className="auth-features__title">{step.title}</h3>
            <p className="auth-features__body">{step.body}</p>
          </li>
        ))}
      </ol>
    </section>
  )
}

export function FlowShowcase() {
  const ref = useReveal<HTMLElement>()
  return (
    <section ref={ref} className="landing__reveal landing__section" aria-labelledby="canvas-title">
      <p className="eyebrow">The canvas</p>
      <h2 className="landing__h2" id="canvas-title">
        Four steps, one line
      </h2>
      <ul className="landing__grid landing__grid--4">
        {CANVAS_STEPS.map((step, i) => (
          <li
            className="landing__card"
            onPointerMove={trackPointer}
            key={step.name}
            style={staggerStyle(i)}
          >
            <h3 className="auth-features__title">{step.name}</h3>
            <p className="auth-features__body">{step.body}</p>
          </li>
        ))}
      </ul>
    </section>
  )
}

export function Capabilities() {
  const ref = useReveal<HTMLElement>()
  return (
    <section ref={ref} className="landing__reveal landing__section" aria-labelledby="cap-title">
      <p className="eyebrow">Built for real use</p>
      <h2 className="landing__h2" id="cap-title">
        What you get
      </h2>
      <ul className="landing__grid landing__grid--3">
        {CAPABILITIES.map((item, i) => (
          <li
            className="landing__card"
            onPointerMove={trackPointer}
            key={item.title}
            style={staggerStyle(i)}
          >
            <h3 className="auth-features__title">{item.title}</h3>
            <p className="auth-features__body">{item.body}</p>
          </li>
        ))}
      </ul>
    </section>
  )
}

export function FinalCta() {
  const ref = useReveal<HTMLElement>()
  return (
    <section
      ref={ref}
      className="landing__reveal landing__section landing__final"
      aria-labelledby="cta-title"
    >
      <h2 className="landing__h2" id="cta-title">
        Start with one agent
      </h2>
      <p className="landing__lede">Create a workspace, add a model key and run your first flow.</p>
      <div className="landing__actions">
        <Link className="btn-primary" to="/signup">
          Create an account <span aria-hidden="true">→</span>
        </Link>
        <Link className="landing__link" to="/login">
          Sign in
        </Link>
      </div>
    </section>
  )
}

export function LandingFooter() {
  return (
    <footer className="auth__foot">
      Pre-release · v0 — <a href="https://design.strataix.in/">building in the open</a>
    </footer>
  )
}
