import { type FormEvent, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ApiError, apiErrorMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { safeNext } from '../auth/guards'
import { AuthShell } from '../components/auth/AuthShell'
import { PasswordReveal, TextField } from '../components/ui/TextField'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

type Errors = { email?: string; password?: string; form?: string }

export default function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [errors, setErrors] = useState<Errors>({})
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return

    const nextErrors: Errors = {}
    if (!email.trim()) nextErrors.email = 'Enter your email.'
    else if (!EMAIL_RE.test(email.trim())) nextErrors.email = 'Enter a valid email'
    if (!password) nextErrors.password = 'Enter your password.'
    setErrors(nextErrors)
    if (nextErrors.email || nextErrors.password) return

    setSubmitting(true)
    try {
      await login(email.trim(), password)
      navigate(safeNext(searchParams.get('next')), { replace: true })
    } catch (error) {
      if (error instanceof ApiError && error.fields) {
        setErrors({ ...error.fields, form: error.message })
      } else {
        setErrors({ form: apiErrorMessage(error) })
      }
      setSubmitting(false)
    }
  }

  return (
    <AuthShell>
      <p className="eyebrow">Sign in</p>
      <h1 className="auth-card__title" id="auth-title">
        Welcome back
      </h1>
      <p className="auth-card__sub">Sign in to your Strataix AI Studio workspace.</p>

      {errors.form && (
        <p className="auth-alert" role="alert">
          {errors.form}
        </p>
      )}

      <form className="auth-form" onSubmit={handleSubmit} noValidate>
        <TextField
          id="email"
          name="email"
          label="Email"
          type="email"
          value={email}
          onChange={(event) => {
            setEmail(event.target.value)
            if (errors.email) setErrors((prev) => ({ ...prev, email: undefined }))
          }}
          error={errors.email}
          placeholder="you@company.com"
          autoComplete="email"
          inputMode="email"
          spellCheck={false}
          disabled={submitting}
        />

        <TextField
          id="password"
          name="password"
          label="Password"
          type={showPassword ? 'text' : 'password'}
          value={password}
          onChange={(event) => {
            setPassword(event.target.value)
            if (errors.password) setErrors((prev) => ({ ...prev, password: undefined }))
          }}
          error={errors.password}
          placeholder="••••••••"
          autoComplete="current-password"
          disabled={submitting}
          fieldClassName="field--password"
          trailing={
            <PasswordReveal
              visible={showPassword}
              disabled={submitting}
              onToggle={() => setShowPassword((current) => !current)}
            />
          }
        />

        <button type="submit" className="btn-primary" disabled={submitting}>
          {submitting ? (
            <>
              <span className="spinner" aria-hidden="true" />
              Signing in…
            </>
          ) : (
            <>
              Sign in <span aria-hidden="true">→</span>
            </>
          )}
        </button>
      </form>

      <p className="auth-card__foot">
        New to Strataix? <Link to="/signup">Create an account</Link>
      </p>
    </AuthShell>
  )
}
