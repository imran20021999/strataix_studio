import { type FormEvent, useState } from 'react'
import { ApiError, api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { Connection, ProviderId } from '../../api/types'
import { Modal } from '../ui/Modal'
import { TextField } from '../ui/TextField'

/** Adds a provider's API key, or replaces the saved one. The saved key is never shown. */
export function KeyDialog({
  provider,
  label,
  existing,
  onSaved,
  onClose,
}: {
  provider: ProviderId
  label: string
  existing: Connection | null
  onSaved: () => void
  onClose: () => void
}) {
  const [apiKey, setApiKey] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (saving) return
    setSaving(true)
    setError(null)
    try {
      if (existing) await api.patch(endpoints.connections.detail(existing.id), { apiKey })
      else await api.post(endpoints.connections.create, { kind: 'llm', provider, apiKey })
      onSaved()
    } catch (caught) {
      const field = caught instanceof ApiError ? caught.fields?.apiKey : undefined
      setError(field ?? apiErrorMessage(caught))
      setSaving(false)
    }
  }

  return (
    <Modal
      title={existing ? `Replace the ${label} key` : `Add your ${label} key`}
      description="The key is encrypted when saved and cannot be shown again."
      onClose={onClose}
    >
      <form onSubmit={(event) => void handleSubmit(event)}>
        <TextField
          id="connection-key"
          label="API key"
          type="password"
          autoComplete="off"
          value={apiKey}
          onChange={(event) => setApiKey(event.target.value)}
          error={error ?? undefined}
          disabled={saving}
          maxLength={500}
        />
        <div className="modal__actions">
          <button type="button" className="btn-ghost btn--inline" onClick={onClose}>
            Cancel
          </button>
          <button
            type="submit"
            className="btn-primary btn--inline"
            disabled={saving || !apiKey.trim()}
          >
            {saving ? 'Saving…' : 'Save key'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
