import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider } from '../auth/AuthContext'
import SignupPage from './SignupPage'

function stubFetch(status: number, body: unknown) {
  const mock = vi.fn(async () => ({
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(body),
  }))
  vi.stubGlobal('fetch', mock)
  return mock
}

function renderSignup() {
  return render(
    <AuthProvider initialUser={null}>
      <MemoryRouter initialEntries={['/signup']}>
        <Routes>
          <Route path="/signup" element={<SignupPage />} />
          <Route path="/studio" element={<div>Studio home</div>} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  )
}

beforeEach(() => {
  localStorage.clear()
  document.documentElement.dataset.theme = 'dark'
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('SignupPage', () => {
  it('requires matching passwords', async () => {
    const fetchMock = stubFetch(201, {})
    const user = userEvent.setup()
    renderSignup()

    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct-horse')
    await user.type(screen.getByLabelText('Confirm password'), 'different-horse')
    await user.click(screen.getByRole('button', { name: /create account/i }))

    expect(screen.getByText('Passwords do not match.')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('requires at least 8 characters', async () => {
    stubFetch(201, {})
    const user = userEvent.setup()
    renderSignup()

    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'short')
    await user.type(screen.getByLabelText('Confirm password'), 'short')
    await user.click(screen.getByRole('button', { name: /create account/i }))

    expect(screen.getByText('Use at least 8 characters.')).toBeInTheDocument()
  })

  it('surfaces a duplicate-email conflict', async () => {
    stubFetch(409, {
      error: { code: 'EMAIL_TAKEN', message: 'An account with that email already exists.' },
    })
    const user = userEvent.setup()
    renderSignup()

    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct-horse')
    await user.type(screen.getByLabelText('Confirm password'), 'correct-horse')
    await user.click(screen.getByRole('button', { name: /create account/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'An account with that email already exists.',
    )
  })

  it('navigates into the studio on success', async () => {
    stubFetch(201, { user: { id: 'u1', email: 'ada@example.com' } })
    const user = userEvent.setup()
    renderSignup()

    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct-horse')
    await user.type(screen.getByLabelText('Confirm password'), 'correct-horse')
    await user.click(screen.getByRole('button', { name: /create account/i }))

    expect(await screen.findByText('Studio home')).toBeInTheDocument()
  })
})
