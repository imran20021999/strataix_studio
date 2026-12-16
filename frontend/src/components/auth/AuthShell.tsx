import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useTheme } from '../../theme/useTheme'
import { MoonIcon, SunIcon } from '../ui/icons'
import { StudioIntro } from './StudioIntro'

export function AuthShell({
  children,
  labelledBy = 'auth-title',
}: {
  children: ReactNode
  labelledBy?: string
}) {
  const { theme, toggle } = useTheme()

  return (
    <main className="auth">
      <div className="auth__aurora" aria-hidden="true" />
      <div className="auth__vignette" aria-hidden="true" />

      <header className="auth__top">
        <div className="auth__lockup">
          <Link className="auth__brand" to="/" aria-label="Strataix AI Studio home">
            <img
              src={theme === 'dark' ? '/brand/wordmark-light.png' : '/brand/wordmark-dark.png'}
              alt="Strataix"
              width={157}
              height={20}
            />
          </Link>
          <span className="auth__product">AI Studio</span>
        </div>
        <button
          type="button"
          className="icon-btn"
          onClick={toggle}
          aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
          aria-pressed={theme === 'light'}
        >
          {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
        </button>
      </header>

      <div className="auth__body">
        <StudioIntro />
        <section className="auth-card" aria-labelledby={labelledBy}>
          {children}
        </section>
      </div>

      <footer className="auth__foot">
        Pre-release · v0 — <a href="https://design.strataix.in/">building in the open</a>
      </footer>
    </main>
  )
}
