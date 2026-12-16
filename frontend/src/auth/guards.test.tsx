import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import type { User } from '../api/types'
import { AuthProvider } from './AuthContext'
import { PublicOnly, RequireAuth, RequireOwner, safeNext } from './guards'

const user: User = { id: 'u1', email: 'ada@example.com', role: 'owner', workspaceName: 'ada' }

function renderRoutes(initialUser: typeof user | null, entry: string) {
  return render(
    <AuthProvider initialUser={initialUser}>
      <MemoryRouter initialEntries={[entry]}>
        <Routes>
          <Route element={<PublicOnly />}>
            <Route path="/login" element={<div>Login screen</div>} />
          </Route>
          <Route element={<RequireAuth />}>
            <Route path="/studio/agents" element={<div>Agents screen</div>} />
          </Route>
          <Route element={<RequireOwner />}>
            <Route path="/studio/members" element={<div>Members screen</div>} />
          </Route>
          <Route path="/studio" element={<div>Studio screen</div>} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  )
}

describe('route guards', () => {
  it('redirects an anonymous deep link to the login screen', () => {
    renderRoutes(null, '/studio/agents')
    expect(screen.getByText('Login screen')).toBeInTheDocument()
    expect(screen.queryByText('Agents screen')).not.toBeInTheDocument()
  })

  it('lets an authenticated user through', () => {
    renderRoutes(user, '/studio/agents')
    expect(screen.getByText('Agents screen')).toBeInTheDocument()
  })

  it('keeps an authenticated user out of the login screen', () => {
    renderRoutes(user, '/login')
    expect(screen.getByText('Studio screen')).toBeInTheDocument()
  })
})

describe('RequireOwner', () => {
  it('lets an owner reach owner-only pages', () => {
    renderRoutes(user, '/studio/members')
    expect(screen.getByText('Members screen')).toBeInTheDocument()
  })

  it('sends members and viewers back to the studio', () => {
    for (const role of ['member', 'viewer'] as const) {
      const { unmount } = renderRoutes({ ...user, role }, '/studio/members')
      expect(screen.getByText('Studio screen')).toBeInTheDocument()
      expect(screen.queryByText('Members screen')).not.toBeInTheDocument()
      unmount()
    }
  })
})

describe('safeNext', () => {
  it('accepts local paths', () => {
    expect(safeNext('/studio/agents')).toBe('/studio/agents')
  })

  it('rejects protocol-relative and absolute URLs', () => {
    expect(safeNext('//evil.example')).toBe('/studio')
    expect(safeNext('https://evil.example')).toBe('/studio')
    expect(safeNext(null)).toBe('/studio')
  })
})
