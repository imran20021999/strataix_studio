import { type FormEvent, useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom'
import { api, apiErrorMessage } from '../api/client'
import { endpoints } from '../api/endpoints'
import type { InvitePreview } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { AuthShell } from '../components/auth/AuthShell'
import { PasswordReveal, TextField } from '../components/ui/TextField'

type Load =
  | { status: 'loading' }
  | { status: 'invalid' }
  | { status: 'ready'; invite: InvitePreview['invite'] }

export default function InvitePage() {
  const { token = '' } = useParams()
  const { user, acceptInvite } = useAuth()
  const navigate = useNavigate()
  const [load, setLoad] = useState<Load>({ status: 'loading' })
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    api
      .get<InvitePreview>(endpoints.invites.link(token), controller.signal)
      .then((data) => setLoad({ status: 'ready', invite: data.invite }))
      .catch(() => {
        if (!controller.signal.aborted) setLoad({ status: 'invalid' })
      })
    return () => controller.abort()
  }, [token])

  if (user && !busy) return <Navigate to="/studio" replace />

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    if (password.length < 8) {
      setError('Use at least 8 characters.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await acceptInvite(token, password)
      navigate('/studio', { replace: true })
    } catch (failure) {
      setError(apiErrorMessage(failure))
      setBusy(false)
    }
  }

  return (
    <AuthShell>
      {load.status === 'invalid' && (
        <>
          <p className="eyebrow">Invitation</p>
          <h1 className="auth-card__title" id="auth-title">
            This link does not work
          </h1>
          <p className="auth-card__sub">
            It may have expired, been used or been revoked. Ask the workspace owner for a new one.
          </p>
          <p className="auth-card__foot">
            Already have an account? <Link to="/login">Sign in</Link>
          </p>
        </>
      )}
      {load.status === 'loading' && (
        <h1 className="auth-card__title" id="auth-title">
          Checking invitation…
        </h1>
      )}
      {load.status === 'ready' && (
        <>
          <p className="eyebrow">Invitation</p>
          <h1 className="auth-card__title" id="auth-title">
            Join {load.invite.workspaceName}
          </h1>
          <p className="auth-card__sub">
            Create a password for {load.invite.email}. You will join as a {load.invite.role}.
          </p>
          {error && (
            <p className="auth-alert" role="alert">
              {error}
            </p>
          )}
          <form className="auth-form" onSubmit={submit} noValidate>
            <TextField
              id="password"
              name="password"
              label="Password"
              type={show ? 'text' : 'password'}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="At least 8 characters"
              autoComplete="new-password"
              disabled={busy}
              fieldClassName="field--password"
              trailing={
                <PasswordReveal
                  visible={show}
                  disabled={busy}
                  onToggle={() => setShow((current) => !current)}
                />
              }
            />
            <button type="submit" className="btn-primary" disabled={busy}>
              {busy ? 'Joining…' : 'Join workspace'}
            </button>
          </form>
        </>
      )}
    </AuthShell>
  )
}
