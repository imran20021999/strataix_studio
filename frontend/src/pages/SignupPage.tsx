import { type FormEvent, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError, apiErrorMessage } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { AuthShell } from '../components/auth/AuthShell'
import { PasswordReveal, TextField } from '../components/ui/TextField'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

type Errors = { email?: string; password?: string; confirm?: string; form?: string }

export default function SignupPage() {
  const { signup } = useAuth()
  const navigate = useNavigate()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [errors, setErrors] = useState<Errors>({})
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return

    const nextErrors: Errors = {}
    if (!email.trim()) nextErrors.email = 'Enter your email.'
    else if (!EMAIL_RE.test(email.trim())) nextErrors.email = 'Enter a valid email'
    if (!password) nextErrors.password = 'Choose a password.'
    else if (password.length < 8) nextErrors.password = 'Use at least 8 characters.'
    if (!confirm) nextErrors.confirm = 'Confirm your password.'
    else if (password !== confirm) nextErrors.confirm = 'Passwords do not match.'

    setErrors(nextErrors)
    if (nextErrors.email || nextErrors.password || nextErrors.confirm) return

    setSubmitting(true)
    try {
      await signup(email.trim(), password)
      navigate('/studio', { replace: true })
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
      <p className="eyebrow">Create account</p>
      <h1 className="auth-card__title" id="auth-title">
        Start building
      </h1>
      <p className="auth-card__sub">Set up your Strataix AI Studio workspace.</p>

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
          placeholder="At least 8 characters"
          autoComplete="new-password"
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

        <TextField
          id="confirm"
          name="confirm"
          label="Confirm password"
          type={showPassword ? 'text' : 'password'}
          value={confirm}
          onChange={(event) => {
            setConfirm(event.target.value)
            if (errors.confirm) setErrors((prev) => ({ ...prev, confirm: undefined }))
          }}
          error={errors.confirm}
          placeholder="Repeat your password"
          autoComplete="new-password"
          disabled={submitting}
        />

        <button type="submit" className="btn-primary" disabled={submitting}>
          {submitting ? (
            <>
              <span className="spinner" aria-hidden="true" />
              Creating account…
            </>
          ) : (
            <>
              Create account <span aria-hidden="true">→</span>
            </>
          )}
        </button>
      </form>

      <p className="auth-card__foot">
        Already have an account? <Link to="/login">Sign in</Link>
      </p>
    </AuthShell>
  )
}
