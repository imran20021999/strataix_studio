import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { Workspace, WorkspaceEnvelope } from '../../api/types'
import { useAuth } from '../../auth/AuthContext'
import { PageHeader } from '../../components/ui/PageHeader'
import { PasswordReveal, TextField } from '../../components/ui/TextField'
import { usePermission } from '../../lib/usePermission'

const MIN_PASSWORD = 8

function PasswordSection() {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<string | null>(null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setDone(null)
    if (next.length < MIN_PASSWORD) {
      setError(`Use at least ${MIN_PASSWORD} characters.`)
      return
    }
    setBusy(true)
    setError(null)
    try {
      await api.post(endpoints.account.password, { currentPassword: current, newPassword: next })
      setCurrent('')
      setNext('')
      setDone('Password changed. Your other devices were signed out.')
    } catch (failure) {
      setError(apiErrorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  const reveal = (
    <PasswordReveal visible={show} disabled={busy} onToggle={() => setShow((value) => !value)} />
  )

  return (
    <form className="settings-form" onSubmit={submit} noValidate>
      <TextField
        id="current-password"
        name="currentPassword"
        label="Current password"
        type={show ? 'text' : 'password'}
        value={current}
        onChange={(event) => setCurrent(event.target.value)}
        autoComplete="current-password"
        disabled={busy}
        fieldClassName="field--password"
        trailing={reveal}
      />
      <TextField
        id="new-password"
        name="newPassword"
        label="New password"
        type={show ? 'text' : 'password'}
        value={next}
        onChange={(event) => setNext(event.target.value)}
        autoComplete="new-password"
        hint={`At least ${MIN_PASSWORD} characters.`}
        disabled={busy}
        fieldClassName="field--password"
        trailing={reveal}
      />
      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}
      {done && (
        <p className="settings-ok" role="status">
          {done}
        </p>
      )}
      <div>
        <button
          type="submit"
          className="btn-primary btn--inline"
          disabled={busy || !current || !next}
        >
          {busy ? 'Changing…' : 'Change password'}
        </button>
      </div>
    </form>
  )
}

function OtherDevices() {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function signOut() {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      await api.post(endpoints.account.revokeOthers)
      setMessage('Signed out everywhere else.')
    } catch (failure) {
      setError(apiErrorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="settings-form">
      <p className="tools-section__note">
        End your sessions on every other browser and device. This one stays signed in.
      </p>
      <div>
        <button type="button" className="btn-ghost btn--inline" onClick={signOut} disabled={busy}>
          {busy ? 'Signing out…' : 'Sign out other devices'}
        </button>
      </div>
      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="settings-ok" role="status">
          {message}
        </p>
      )}
    </div>
  )
}

function WorkspaceSection({
  workspace,
  canRename,
  onSaved,
}: {
  workspace: Workspace
  canRename: boolean
  onSaved: (workspace: Workspace) => void
}) {
  const { refreshUser } = useAuth()
  const [name, setName] = useState(workspace.name)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    if (!name.trim()) {
      setError('Enter a name.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const data = await api.patch<WorkspaceEnvelope>(endpoints.workspace.detail, {
        name: name.trim(),
      })
      setName(data.workspace.name)
      onSaved(data.workspace)
      await refreshUser()
    } catch (failure) {
      setError(apiErrorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  if (!canRename) {
    return (
      <dl className="settings-facts">
        <dt>Name</dt>
        <dd>{workspace.name}</dd>
      </dl>
    )
  }

  return (
    <form className="settings-form" onSubmit={submit} noValidate>
      <TextField
        id="workspace-name"
        name="name"
        label="Workspace name"
        value={name}
        onChange={(event) => setName(event.target.value)}
        maxLength={120}
        disabled={busy}
      />
      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}
      <div>
        <button
          type="submit"
          className="btn-primary btn--inline"
          disabled={busy || name.trim() === workspace.name}
        >
          {busy ? 'Saving…' : 'Save name'}
        </button>
      </div>
    </form>
  )
}

export default function SettingsPage() {
  const { user } = useAuth()
  const canRename = usePermission('manage')
  const [workspace, setWorkspace] = useState<Workspace | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (signal?: AbortSignal) => {
    try {
      const data = await api.get<WorkspaceEnvelope>(endpoints.workspace.detail, signal)
      setWorkspace(data.workspace)
    } catch (failure) {
      if (!signal?.aborted) setError(apiErrorMessage(failure))
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal)
    return () => controller.abort()
  }, [load])

  return (
    <div className="page">
      <PageHeader
        eyebrow="Settings"
        title="Settings"
        subtitle="Your account, your workspace and the limits that apply to its runs."
      />
      {error && (
        <div className="inline-error" role="alert">
          <p>{error}</p>
        </div>
      )}

      <section className="tools-section" aria-labelledby="account-title">
        <h2 className="tools-section__title" id="account-title">
          Account
        </h2>
        <dl className="settings-facts">
          <dt>Email</dt>
          <dd>{user?.email}</dd>
          <dt>Role</dt>
          <dd>{user?.role}</dd>
        </dl>
        <PasswordSection />
      </section>

      <section className="tools-section" aria-labelledby="devices-title">
        <h2 className="tools-section__title" id="devices-title">
          Devices
        </h2>
        <OtherDevices />
      </section>

      {workspace && (
        <>
          <section className="tools-section" aria-labelledby="workspace-title">
            <h2 className="tools-section__title" id="workspace-title">
              Workspace
            </h2>
            <WorkspaceSection workspace={workspace} canRename={canRename} onSaved={setWorkspace} />
            <dl className="settings-facts">
              <dt>People</dt>
              <dd>{workspace.memberCount}</dd>
            </dl>
          </section>

          <section className="tools-section" aria-labelledby="limits-title">
            <h2 className="tools-section__title" id="limits-title">
              Run limits
            </h2>
            <dl className="settings-facts">
              <dt>Runs at once</dt>
              <dd>{workspace.maxConcurrentRuns}</dd>
              <dt>Steps per run</dt>
              <dd>{workspace.limits.steps}</dd>
              <dt>Seconds per run</dt>
              <dd>{workspace.limits.seconds}</dd>
              <dt>Tokens per run</dt>
              <dd>{workspace.limits.tokens.toLocaleString('en-US')}</dd>
            </dl>
          </section>
        </>
      )}
    </div>
  )
}
