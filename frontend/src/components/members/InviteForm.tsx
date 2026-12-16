import { type FormEvent, useState } from 'react'
import { api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { InviteCreated, InviteRole } from '../../api/types'
import { TextField } from '../ui/TextField'

/** Creates an invite and shows its link once; the server keeps only a hash of the token. */
export function InviteForm({ onCreated }: { onCreated: () => void }) {
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<InviteRole>('member')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [link, setLink] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError(null)
    setLink(null)
    setCopied(false)
    try {
      const data = await api.post<InviteCreated>(endpoints.invites.create, {
        email: email.trim(),
        role,
      })
      setLink(`${window.location.origin}/invite/${data.invite.token}`)
      setEmail('')
      onCreated()
    } catch (failure) {
      setError(apiErrorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  async function copy() {
    if (!link) return
    await navigator.clipboard.writeText(link)
    setCopied(true)
  }

  return (
    <section className="tools-section" aria-labelledby="invite-title">
      <h2 className="tools-section__title" id="invite-title">
        Invite someone
      </h2>
      <p className="tools-section__note">
        Send them the link yourself. It works once, for that email, for 7 days.
      </p>
      <form className="invite-form" onSubmit={submit} noValidate>
        <TextField
          id="invite-email"
          name="email"
          label="Email"
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          placeholder="teammate@company.com"
          autoComplete="off"
          disabled={busy}
        />
        <label className="field" htmlFor="invite-role">
          <span className="field__label">Role</span>
          <select
            id="invite-role"
            className="field__input"
            value={role}
            onChange={(event) => setRole(event.target.value as InviteRole)}
            disabled={busy}
          >
            <option value="member">Member — builds and runs</option>
            <option value="viewer">Viewer — read only, can run</option>
          </select>
        </label>
        <button type="submit" className="btn-primary btn--inline" disabled={busy || !email.trim()}>
          {busy ? 'Creating…' : 'Create invite link'}
        </button>
      </form>
      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}
      {link && (
        <div className="invite-link" role="status">
          <p className="tools-section__note">Copy this link now. It is not shown again.</p>
          <code className="invite-link__url">{link}</code>
          <button type="button" className="btn-ghost btn--inline" onClick={copy}>
            {copied ? 'Copied' : 'Copy link'}
          </button>
        </div>
      )}
    </section>
  )
}
