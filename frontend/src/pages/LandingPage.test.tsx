import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import type { User } from '../api/types'
import { AuthProvider } from '../auth/AuthContext'
import { RootPage } from '../router'

function renderAt(user: User | null) {
  return render(
    <AuthProvider initialUser={user}>
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<RootPage />} />
          <Route path="/studio" element={<div>Studio home</div>} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  )
}

describe('LandingPage', () => {
  beforeEach(() => {
    localStorage.clear()
    document.documentElement.dataset.theme = 'dark'
  })

  it('has one main heading and links to sign up and sign in', () => {
    renderAt(null)
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    const signUps = screen.getAllByRole('link', { name: /create an account/i })
    const signIns = screen.getAllByRole('link', { name: /^sign in$/i })
    expect(signUps.length).toBeGreaterThanOrEqual(2)
    for (const link of signUps) expect(link).toHaveAttribute('href', '/signup')
    for (const link of signIns) expect(link).toHaveAttribute('href', '/login')
  })

  it('names the four canvas steps and gives every section a heading', () => {
    renderAt(null)
    const canvas = screen.getByRole('region', { name: /four steps, one line/i })
    for (const step of ['Input', 'Agent', 'MCP tool', 'Output']) {
      expect(within(canvas).getByRole('heading', { name: step })).toBeInTheDocument()
    }
    expect(screen.getAllByRole('region')).toHaveLength(5)
  })

  it('lists the supported model providers', () => {
    renderAt(null)
    const list = screen.getByRole('list', { name: /supported model providers/i })
    expect(
      within(list)
        .getAllByRole('listitem')
        .map((li) => li.textContent),
    ).toEqual(['Anthropic', 'OpenAI', 'Google Gemini', 'Mistral', 'DeepSeek'])
  })

  it('switches and remembers the theme', async () => {
    renderAt(null)
    await userEvent.click(screen.getByRole('button', { name: /switch to light theme/i }))
    expect(localStorage.getItem('sx-theme')).toBe('light')
    expect(screen.getByRole('button', { name: /switch to dark theme/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })

  it('sends a signed-in user to the studio instead', () => {
    renderAt({ id: 'u1', email: 'a@example.com', role: 'owner', workspaceName: 'a' })
    expect(screen.getByText('Studio home')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 1 })).not.toBeInTheDocument()
  })
})
