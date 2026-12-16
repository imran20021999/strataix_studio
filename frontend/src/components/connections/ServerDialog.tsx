import { type FormEvent, useState } from 'react'
import { ApiError, api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { Connection } from '../../api/types'
import { headersToText, parseRequest, SECRET_MASK } from '../../lib/toolRequest'
import { Modal } from '../ui/Modal'
import { TextField } from '../ui/TextField'

/** Saved header values are never sent to the browser; each shows as a mask that keeps it. */
function maskedText(existing: Connection | null): string {
  const names = existing?.headerNames ?? []
  return headersToText(Object.fromEntries(names.map((name) => [name, SECRET_MASK])))
}

/** Adds or edits an MCP server connection. */
export function ServerDialog({
  existing,
  onSaved,
  onClose,
}: {
  existing: Connection | null
  onSaved: () => void
  onClose: () => void
}) {
  const [name, setName] = useState(existing?.name ?? '')
  const [url, setUrl] = useState(existing?.url ?? '')
  const [headersText, setHeadersText] = useState(() => maskedText(existing))
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (saving) return
    const parsed = parseRequest(headersText, '')
    if (!parsed.ok) {
      setErrors(parsed.errors)
      return
    }
    setSaving(true)
    setErrors({})
    setFormError(null)
    const payload = { name: name.trim(), url: url.trim(), headers: parsed.value.headers }
    try {
      if (existing) await api.patch(endpoints.connections.detail(existing.id), payload)
      else await api.post(endpoints.connections.create, { ...payload, kind: 'mcp' })
      onSaved()
    } catch (caught) {
      if (caught instanceof ApiError && caught.fields) setErrors(caught.fields)
      setFormError(apiErrorMessage(caught))
      setSaving(false)
    }
  }

  return (
    <Modal title={existing ? 'Edit MCP server' : 'Add MCP server'} onClose={onClose}>
      <form onSubmit={(event) => void handleSubmit(event)}>
        <TextField
          id="server-name"
          label="Name"
          value={name}
          onChange={(event) => setName(event.target.value)}
          error={errors.name}
          disabled={saving}
          maxLength={80}
        />
        <TextField
          id="server-url"
          label="Server URL"
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          error={errors.url}
          hint="The server's streamable HTTP endpoint. Its host must be on the server's allowlist."
          placeholder="https://mcp.example.com/mcp"
          disabled={saving}
          maxLength={500}
        />
        <div className="field">
          <label className="field__label" htmlFor="server-headers">
            Headers
          </label>
          <textarea
            id="server-headers"
            className="textarea"
            rows={3}
            value={headersText}
            onChange={(event) => setHeadersText(event.target.value)}
            disabled={saving}
            maxLength={4000}
            placeholder="Authorization: Bearer your-token"
          />
          <p className="field__hint">
            One header per line as Name: value. Saved values show as {SECRET_MASK}; leave that to
            keep them. A new URL needs the values again.
          </p>
          {errors.headers && (
            <p className="field__error" role="alert">
              {errors.headers}
            </p>
          )}
        </div>
        {formError && (
          <p className="field__error" role="alert">
            {formError}
          </p>
        )}
        <div className="modal__actions">
          <button type="button" className="btn-ghost btn--inline" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn-primary btn--inline" disabled={saving}>
            {saving ? 'Saving…' : 'Save'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
