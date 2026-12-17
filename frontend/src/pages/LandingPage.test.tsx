import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { User } from '../api/types'
import { AuthProvider } from '../auth/AuthContext'
import { RootPage } from '../router'

function renderAt(user: User | null, path = '/') {
  return render(
    <AuthProvider initialUser={user}>
      <MemoryRouter initialEntries={[path]}>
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

  it('gives every section a heading and links the section nav to them', () => {
    renderAt(null)
    const nav = screen.getByRole('navigation', { name: 'Sections' })
    const hrefs = within(nav)
      .getAllByRole('link')
      .map((link) => link.getAttribute('href'))
    expect(hrefs).toEqual(['#how', '#features', '#workspaces', '#start', '#faq'])
    for (const href of hrefs) expect(document.querySelector(href ?? '')).not.toBeNull()
    expect(screen.getAllByRole('region')).toHaveLength(7)
  })

  it('answers the common questions in the FAQ', async () => {
    renderAt(null)
    const faq = screen.getByRole('region', { name: /questions people ask/i })
    expect(within(faq).getAllByText(/\?$/)).toHaveLength(5)
    await userEvent.click(within(faq).getByText(/are my provider keys stored/i))
    expect(within(faq).getByText(/never shows them again/i)).toBeVisible()
  })

  it('keeps the animated heading readable as one sentence', () => {
    renderAt(null)
    const h1 = screen.getByRole('heading', { level: 1 })
    expect(h1.textContent?.replace(/\s+/g, ' ').trim()).toBe('Build agents. Run them as flows.')
  })

  it('scrolls to the section named in the URL hash on load', async () => {
    const scroll = vi.fn()
    Element.prototype.scrollIntoView = scroll
    renderAt(null, '/#faq')
    await waitFor(() => expect(scroll).toHaveBeenCalled())
    expect(scroll.mock.instances[0]).toBe(document.getElementById('faq'))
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
