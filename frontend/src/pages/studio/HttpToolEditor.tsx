import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError, api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { CustomTool, ToolMethod, ToolParam } from '../../api/types'
import { ToolParamsEditor } from '../../components/tools/ToolParamsEditor'
import { ToolRequestEditor } from '../../components/tools/ToolRequestEditor'
import { ArrowLeftIcon, SaveIcon, TrashIcon } from '../../components/ui/icons'
import { ConfirmDialog } from '../../components/ui/Modal'
import { PageHeader } from '../../components/ui/PageHeader'
import { ReadOnlyNotice } from '../../components/ui/ReadOnlyNotice'
import { TextField } from '../../components/ui/TextField'
import { bodyToText, headersToText, parseRequest } from '../../lib/toolRequest'
import { usePermission } from '../../lib/usePermission'

type Draft = {
  name: string
  description: string
  urlTemplate: string
  parameters: ToolParam[]
  method: ToolMethod
  headersText: string
  bodyText: string
}

const EMPTY_DRAFT: Draft = {
  name: '',
  description: '',
  urlTemplate: 'https://',
  parameters: [],
  method: 'GET',
  headersText: '',
  bodyText: '',
}

function toDraft(tool: CustomTool): Draft {
  return {
    name: tool.name,
    description: tool.description,
    urlTemplate: tool.urlTemplate,
    parameters: tool.parameters,
    method: tool.method,
    headersText: headersToText(tool.headers),
    bodyText: bodyToText(tool.body),
  }
}

function payloadOf(draft: Draft) {
  return {
    name: draft.name.trim(),
    description: draft.description.trim(),
    urlTemplate: draft.urlTemplate.trim(),
    parameters: draft.parameters.map((param) => ({
      ...param,
      name: param.name.trim(),
      description: param.description.trim(),
    })),
  }
}

type Props = { tool: CustomTool | null }

/** Editor for an HTTP tool; `tool` is null while creating a new one. */
export default function HttpToolEditor({ tool }: Props) {
  const readOnly = !usePermission('build')
  const id = tool?.id ?? 'new'
  const isNew = tool === null
  const navigate = useNavigate()

  const initial = tool ? toDraft(tool) : EMPTY_DRAFT
  const [draft, setDraft] = useState<Draft>(initial)
  const [baseline, setBaseline] = useState(() => JSON.stringify(initial))
  const [version, setVersion] = useState<number | null>(tool?.version ?? null)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [savedOnce, setSavedOnce] = useState(false)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)

  const dirty = useMemo(() => JSON.stringify(draft) !== baseline, [draft, baseline])

  const FIELD_KEYS: Record<keyof Draft, string> = {
    name: 'name',
    description: 'description',
    urlTemplate: 'url_template',
    parameters: 'parameters',
    method: 'method',
    headersText: 'headers',
    bodyText: 'body',
  }

  function update<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }))
    const errorKey = FIELD_KEYS[key]
    setFieldErrors((current) => {
      const stale = Object.keys(current).filter(
        (name) => name === errorKey || name.startsWith(`${errorKey}.`),
      )
      if (stale.length === 0) return current
      const next = { ...current }
      for (const name of stale) delete next[name]
      return next
    })
  }

  async function handleSave() {
    if (saving) return
    const parsed = parseRequest(draft.headersText, draft.bodyText)
    if (!parsed.ok) {
      setFieldErrors(parsed.errors)
      return
    }
    setSaving(true)
    setSaveError(null)
    setFieldErrors({})
    const payload = {
      ...payloadOf(draft),
      kind: 'http' as const,
      method: draft.method,
      headers: parsed.value.headers,
      body: parsed.value.body,
    }

    try {
      if (isNew) {
        const response = await api.post<{ tool: CustomTool }>(endpoints.tools.create, payload)
        setSavedOnce(true)
        navigate(`/studio/tools/${response.tool.id}`, { replace: true })
      } else {
        if (version === null) return
        const response = await api.patch<{ tool: CustomTool }>(endpoints.tools.detail(id), {
          ...payload,
          version,
        })
        const saved = toDraft(response.tool)
        setDraft(saved)
        setBaseline(JSON.stringify(saved))
        setVersion(response.tool.version)
        setSavedOnce(true)
      }
    } catch (error) {
      if (error instanceof ApiError && error.fields) setFieldErrors(error.fields)
      setSaveError(apiErrorMessage(error))
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete() {
    if (isNew) return
    setDeleting(true)
    try {
      await api.delete(endpoints.tools.detail(id))
      navigate('/studio/tools', { replace: true })
    } catch (error) {
      setSaveError(apiErrorMessage(error))
      setDeleting(false)
      setConfirmDelete(false)
    }
  }

  const paramError = Object.entries(fieldErrors).find(
    ([key]) => key === 'parameters' || key.startsWith('parameters.'),
  )?.[1]

  return (
    <div className="page page--editor">
      <PageHeader
        eyebrow={isNew ? 'Tools / New' : 'Tools / Edit'}
        title={isNew ? 'New tool' : draft.name || 'Untitled tool'}
        subtitle="An HTTP API an agent can call during a run, with any method. Only https hosts on the server allowlist are reached."
        actions={
          <>
            <Link to="/studio/tools" className="btn-ghost btn--inline">
              <ArrowLeftIcon />
              Tools
            </Link>
            {!isNew && !readOnly && (
              <button
                type="button"
                className="btn-ghost btn--inline btn--danger-text"
                onClick={() => setConfirmDelete(true)}
                disabled={saving}
              >
                <TrashIcon />
                Delete
              </button>
            )}
            {!readOnly && (
              <button
                type="button"
                className="btn-primary btn--inline"
                onClick={() => void handleSave()}
                disabled={saving || (!isNew && !dirty)}
              >
                <SaveIcon />
                {saving ? 'Saving…' : 'Save'}
              </button>
            )}
          </>
        }
      />

      {readOnly && <ReadOnlyNotice />}
      <div className="editor-status">
        {dirty ? (
          <span className="editor-status__dirty">Unsaved changes</span>
        ) : savedOnce ? (
          <span className="editor-status__saved">Saved</span>
        ) : (
          <span />
        )}
        {saveError && (
          <span className="editor-status__error" role="alert">
            {saveError}
          </span>
        )}
      </div>

      <form className="editor-form" onSubmit={(event) => event.preventDefault()}>
        <fieldset className="editor-fieldset" disabled={readOnly}>
          <div className="editor-row">
            <TextField
              id="tool-name"
              label="Name"
              value={draft.name}
              onChange={(event) => update('name', event.target.value)}
              error={fieldErrors.name}
              hint="Letters, digits, underscores and hyphens. The model uses this name."
              disabled={saving}
              maxLength={64}
            />
            <TextField
              id="tool-url"
              label="URL"
              value={draft.urlTemplate}
              onChange={(event) => update('urlTemplate', event.target.value)}
              error={fieldErrors.url_template}
              hint="https only. Put inputs in braces, for example {order_id}."
              disabled={saving}
              maxLength={500}
            />
          </div>

          <div className="field">
            <label className="field__label" htmlFor="tool-description">
              Description
            </label>
            <textarea
              id="tool-description"
              className="textarea"
              rows={3}
              value={draft.description}
              onChange={(event) => update('description', event.target.value)}
              disabled={saving}
              maxLength={1000}
              placeholder="Tell the model what this tool does and when to use it."
            />
            {fieldErrors.description && (
              <p className="field__error" role="alert">
                {fieldErrors.description}
              </p>
            )}
          </div>

          <ToolParamsEditor
            parameters={draft.parameters}
            onChange={(next) => update('parameters', next)}
            error={paramError}
            disabled={saving}
          />

          <ToolRequestEditor
            method={draft.method}
            headersText={draft.headersText}
            bodyText={draft.bodyText}
            errors={fieldErrors}
            disabled={saving}
            onMethodChange={(next) => update('method', next)}
            onHeadersChange={(next) => update('headersText', next)}
            onBodyChange={(next) => update('bodyText', next)}
          />
        </fieldset>
      </form>

      {confirmDelete && (
        <ConfirmDialog
          title="Delete this tool?"
          message="Agents that use it will stop calling it. This cannot be undone."
          confirmLabel="Delete tool"
          busy={deleting}
          onConfirm={() => void handleDelete()}
          onCancel={() => setConfirmDelete(false)}
        />
      )}
    </div>
  )
}
