import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../../auth/AuthContext'
import {
  BotIcon,
  KeyIcon,
  LogOutIcon,
  MoonIcon,
  SettingsIcon,
  SunIcon,
  ToolIcon,
  UsersIcon,
  WorkflowIcon,
} from '../../components/ui/icons'
import { useTheme } from '../../theme/useTheme'

export default function StudioLayout() {
  const { user, logout } = useAuth()
  const { theme, toggle } = useTheme()
  const navigate = useNavigate()

  async function handleLogout() {
    try {
      await logout()
    } finally {
      navigate('/login', { replace: true })
    }
  }

  return (
    <div className="studio">
      <aside className="studio__sidebar">
        <Link to="/studio" className="studio__brand" aria-label="Strataix Studio home">
          <img
            src={theme === 'dark' ? '/brand/wordmark-light.png' : '/brand/wordmark-dark.png'}
            alt="Strataix"
            width={157}
            height={20}
          />
        </Link>

        <nav className="studio__nav" aria-label="Studio">
          <NavLink
            to="/studio/agents"
            className={({ isActive }) => `studio__nav-link${isActive ? ' is-active' : ''}`}
          >
            <BotIcon />
            Agents
          </NavLink>
          <NavLink
            to="/studio/tools"
            className={({ isActive }) => `studio__nav-link${isActive ? ' is-active' : ''}`}
          >
            <ToolIcon />
            Tools
          </NavLink>
          <NavLink
            to="/studio/workflows"
            className={({ isActive }) => `studio__nav-link${isActive ? ' is-active' : ''}`}
          >
            <WorkflowIcon />
            Workflows
          </NavLink>
          <NavLink
            to="/studio/connections"
            className={({ isActive }) => `studio__nav-link${isActive ? ' is-active' : ''}`}
          >
            <KeyIcon />
            Connections
          </NavLink>
          <NavLink
            to="/studio/settings"
            className={({ isActive }) => `studio__nav-link${isActive ? ' is-active' : ''}`}
          >
            <SettingsIcon />
            Settings
          </NavLink>
          {user?.role === 'owner' && (
            <NavLink
              to="/studio/members"
              className={({ isActive }) => `studio__nav-link${isActive ? ' is-active' : ''}`}
            >
              <UsersIcon />
              Members
            </NavLink>
          )}
        </nav>

        <div className="studio__sidebar-foot">
          <span className="studio__user" title={`${user?.email} · ${user?.role}`}>
            {user?.email}
            <small className="studio__role">
              {user?.workspaceName} · {user?.role}
            </small>
          </span>
          <button
            type="button"
            className="icon-btn"
            onClick={handleLogout}
            aria-label="Sign out"
            title="Sign out"
          >
            <LogOutIcon />
          </button>
        </div>
      </aside>

      <div className="studio__main">
        <header className="studio__topbar">
          <span className="studio__crumb">Strataix Studio</span>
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
        <main className="studio__content">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
