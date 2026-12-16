import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider } from '../auth/AuthContext'
import LoginPage from './LoginPage'

function stubFetch(status: number, body: unknown) {
  const mock = vi.fn(async () => ({
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(body),
  }))
  vi.stubGlobal('fetch', mock)
  return mock
}

function renderLogin(entry = '/login') {
  return render(
    <AuthProvider initialUser={null}>
      <MemoryRouter initialEntries={[entry]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/studio" element={<div>Studio home</div>} />
          <Route path="/studio/agents" element={<div>Agents page</div>} />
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

describe('LoginPage', () => {
  it('presents the AI Studio intro beside the sign-in card', () => {
    stubFetch(200, {})
    renderLogin()

    expect(
      screen.getByRole('complementary', { name: /about strataix ai studio/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /build agents/i })).toBeInTheDocument()
    expect(screen.getByText(/sign in to your strataix ai studio workspace/i)).toBeInTheDocument()
  })

  it('reports both fields when submitted empty without calling the API', async () => {
    const fetchMock = stubFetch(200, {})
    const user = userEvent.setup()
    renderLogin()

    await user.click(screen.getByRole('button', { name: /^sign in/i }))

    expect(screen.getByText('Enter your email.')).toBeInTheDocument()
    expect(screen.getByText('Enter your password.')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('rejects a malformed email', async () => {
    stubFetch(200, {})
    const user = userEvent.setup()
    renderLogin()

    await user.type(screen.getByLabelText('Email'), 'not-an-email')
    await user.type(screen.getByLabelText('Password'), 'correct-horse')
    await user.click(screen.getByRole('button', { name: /^sign in/i }))

    expect(screen.getByText('Enter a valid email')).toBeInTheDocument()
  })

  it('posts credentials and navigates after a successful login', async () => {
    const fetchMock = stubFetch(200, { user: { id: 'u1', email: 'ada@example.com' } })
    const user = userEvent.setup()
    renderLogin()

    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct-horse')
    await user.click(screen.getByRole('button', { name: /^sign in/i }))

    expect(await screen.findByText('Studio home')).toBeInTheDocument()
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/auth/login')
    expect(init.method).toBe('POST')
    expect(init.credentials).toBe('include')
    expect(JSON.parse(String(init.body))).toEqual({
      email: 'ada@example.com',
      password: 'correct-horse',
    })
  })

  it('shows the server message for bad credentials', async () => {
    stubFetch(401, {
      error: { code: 'UNAUTHENTICATED', message: 'Sign in to continue.' },
    })
    const user = userEvent.setup()
    renderLogin()

    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'wrong-password')
    await user.click(screen.getByRole('button', { name: /^sign in/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Sign in to continue.')
    expect(screen.queryByText('Studio home')).not.toBeInTheDocument()
  })

  it('returns to the requested page after login', async () => {
    stubFetch(200, { user: { id: 'u1', email: 'ada@example.com' } })
    const user = userEvent.setup()
    renderLogin('/login?next=%2Fstudio%2Fagents')

    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct-horse')
    await user.click(screen.getByRole('button', { name: /^sign in/i }))

    expect(await screen.findByText('Agents page')).toBeInTheDocument()
  })

  it('refuses a protocol-relative redirect target', async () => {
    stubFetch(200, { user: { id: 'u1', email: 'ada@example.com' } })
    const user = userEvent.setup()
    renderLogin('/login?next=%2F%2Fevil.example')

    await user.type(screen.getByLabelText('Email'), 'ada@example.com')
    await user.type(screen.getByLabelText('Password'), 'correct-horse')
    await user.click(screen.getByRole('button', { name: /^sign in/i }))

    expect(await screen.findByText('Studio home')).toBeInTheDocument()
  })

  it('toggles password visibility without losing the value', async () => {
    stubFetch(200, {})
    const user = userEvent.setup()
    renderLogin()

    const password = screen.getByLabelText('Password')
    await user.type(password, 'correct-horse')
    expect(password).toHaveAttribute('type', 'password')

    await user.click(screen.getByRole('button', { name: 'Show password' }))
    expect(password).toHaveAttribute('type', 'text')
    expect(password).toHaveValue('correct-horse')

    await user.click(screen.getByRole('button', { name: 'Hide password' }))
    expect(password).toHaveAttribute('type', 'password')
  })

  it('toggles and persists the theme', async () => {
    stubFetch(200, {})
    const user = userEvent.setup()
    renderLogin()

    expect(document.documentElement.dataset.theme).toBe('dark')
    await user.click(screen.getByRole('button', { name: 'Switch to light theme' }))
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(localStorage.getItem('sx-theme')).toBe('light')
  })
})
