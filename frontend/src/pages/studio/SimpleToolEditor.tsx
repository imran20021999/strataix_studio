import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError, api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { Agent, AgentPage, CustomTool } from '../../api/types'
import { KnowledgeDocuments } from '../../components/tools/KnowledgeDocuments'
import { McpServerFields } from '../../components/tools/McpServerFields'
import { ArrowLeftIcon, SaveIcon, TrashIcon } from '../../components/ui/icons'
import { ConfirmDialog } from '../../components/ui/Modal'
import { PageHeader } from '../../components/ui/PageHeader'
import { ReadOnlyNotice } from '../../components/ui/ReadOnlyNotice'
import { TextField } from '../../components/ui/TextField'
import { usePermission } from '../../lib/usePermission'

type Kind = 'knowledge' | 'agent' | 'mcp'

const COPY: Record<
  Kind,
  { newTitle: string; subtitle: string; placeholder: string; deleteNote: string }
> = {
  knowledge: {
    newTitle: 'New knowledge tool',
    subtitle:
      'A searchable library of your documents. The agent asks it a question and gets back the closest passages.',
    placeholder: 'Say what these documents cover so the model knows when to search them.',
    deleteNote: 'Its documents are deleted too. Agents that use it will stop searching it.',
  },
  agent: {
    newTitle: 'New agent tool',
    subtitle:
      'Lets an agent hand a task to another of your agents and use its reply. The other agent works alone, with no tools of its own.',
    placeholder: 'Say what the other agent is good at so the model knows when to ask it.',
    deleteNote: 'Agents that use it will stop calling the other agent.',
  },
  mcp: {
    newTitle: 'New MCP server tool',
    subtitle:
      "Connects a Model Context Protocol server. Every tool it offers is given to agents that use it, named after this tool and the server's tool.",
    placeholder: 'Say what this server does so the model knows when to use its tools.',
    deleteNote: "Agents that use it will lose the server's tools.",
  },
}

/** The fields that decide whether there are unsaved changes. */
function snapshot(tool: CustomTool | null): string {
  return JSON.stringify([
    tool?.name ?? '',
    tool?.description ?? '',
    tool?.agentId ?? '',
    tool?.connectionId ?? '',
  ])
}

type Props = { kind: Kind; tool: CustomTool | null }

/** Editor for kinds without request templates: knowledge (plus documents), agent and MCP. */
export default function SimpleToolEditor({ kind, tool }: Props) {
  const readOnly = !usePermission('build')
  const copy = COPY[kind]
  const [agentId, setAgentId] = useState(tool?.agentId ?? '')
  const [agents, setAgents] = useState<Agent[]>([])
  useEffect(() => {
    if (kind !== 'agent') return
    api
      .get<AgentPage>(endpoints.agents.list({ limit: 100 }))
      .then((page) => setAgents(page.agents))
      .catch(() => setAgents([]))
  }, [kind])

  const navigate = useNavigate()
  const isNew = tool === null
  const [name, setName] = useState(tool?.name ?? '')
  const [description, setDescription] = useState(tool?.description ?? '')
  const [connectionId, setConnectionId] = useState(tool?.connectionId ?? '')
  const [baseline, setBaseline] = useState(() => snapshot(tool))
  const [version, setVersion] = useState(tool?.version ?? null)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [savedOnce, setSavedOnce] = useState(false)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)

  const dirty = useMemo(
    () => JSON.stringify([name, description, agentId, connectionId]) !== baseline,
    [name, description, agentId, connectionId, baseline],
  )

  function kindFields(): Record<string, unknown> {
    if (kind === 'agent') return { agentId }
    if (kind === 'mcp') return { connectionId: connectionId || null }
    return {}
  }

  async function handleSave() {
    if (saving) return
    setSaveError(null)
    setFieldErrors({})
    setSaving(true)
    const payload = { name: name.trim(), description: description.trim(), ...kindFields() }
    try {
      if (tool === null) {
        const response = await api.post<{ tool: CustomTool }>(endpoints.tools.create, {
          ...payload,
          kind,
        })
        navigate(`/studio/tools/${response.tool.id}`, { replace: true })
      } else {
        if (version === null) return
        const response = await api.patch<{ tool: CustomTool }>(endpoints.tools.detail(tool.id), {
          ...payload,
          version,
        })
        setBaseline(snapshot(response.tool))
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
    if (tool === null) return
    setDeleting(true)
    try {
      await api.delete(endpoints.tools.detail(tool.id))
      navigate('/studio/tools', { replace: true })
    } catch (error) {
      setSaveError(apiErrorMessage(error))
      setDeleting(false)
      setConfirmDelete(false)
    }
  }

  return (
    <div className="page page--editor">
      <PageHeader
        eyebrow={isNew ? 'Tools / New' : 'Tools / Edit'}
        title={isNew ? copy.newTitle : name || 'Untitled tool'}
        subtitle={copy.subtitle}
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
          <TextField
            id="tool-name"
            label="Name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            error={fieldErrors.name}
            hint="Letters, digits, underscores and hyphens. The model uses this name."
            disabled={saving}
            maxLength={64}
          />
          <div className="field">
            <label className="field__label" htmlFor="tool-description">
              Description
            </label>
            <textarea
              id="tool-description"
              className="textarea"
              rows={3}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              disabled={saving}
              maxLength={1000}
              placeholder={copy.placeholder}
            />
            {fieldErrors.description && (
              <p className="field__error" role="alert">
                {fieldErrors.description}
              </p>
            )}
          </div>
          {kind === 'agent' && (
            <div className="field">
              <label className="field__label" htmlFor="tool-agent">
                Agent to call
              </label>
              <select
                id="tool-agent"
                className="input"
                value={agentId}
                onChange={(event) => setAgentId(event.target.value)}
                disabled={saving}
              >
                <option value="">Choose an agent…</option>
                {agents.map((agent) => (
                  <option key={agent.id} value={agent.id}>
                    {agent.name}
                  </option>
                ))}
              </select>
              {fieldErrors.agent_id && (
                <p className="field__error" role="alert">
                  {fieldErrors.agent_id}
                </p>
              )}
            </div>
          )}
          {kind === 'mcp' && (
            <McpServerFields
              connectionId={connectionId}
              errors={fieldErrors}
              disabled={saving}
              onConnectionChange={setConnectionId}
            />
          )}
        </fieldset>
      </form>

      {kind !== 'knowledge' ? null : tool ? (
        <KnowledgeDocuments toolId={tool.id} />
      ) : (
        <p className="tools-section__note">Save the tool first, then add documents to it.</p>
      )}

      {confirmDelete && (
        <ConfirmDialog
          title="Delete this tool?"
          message={`${copy.deleteNote} This cannot be undone.`}
          confirmLabel="Delete tool"
          busy={deleting}
          onConfirm={() => void handleDelete()}
          onCancel={() => setConfirmDelete(false)}
        />
      )}
    </div>
  )
}
