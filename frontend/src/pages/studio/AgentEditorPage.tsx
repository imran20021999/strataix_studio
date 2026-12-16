import { useEffect, useMemo, useState } from 'react'
import { Link, useBlocker, useNavigate, useParams } from 'react-router-dom'
import { FALLBACK_PROVIDERS, providerInfo } from '../../../shared/constants'
import { ApiError, api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type {
  Agent,
  CustomTool,
  CustomToolPage,
  ProviderId,
  ProviderInfo,
  ProviderList,
} from '../../api/types'
import { AgentRunPanel } from '../../components/agents/AgentRunPanel'
import { AgentToolPicker } from '../../components/agents/AgentToolPicker'
import { ArrowLeftIcon, SaveIcon, TrashIcon } from '../../components/ui/icons'
import { ConfirmDialog } from '../../components/ui/Modal'
import { PageHeader } from '../../components/ui/PageHeader'
import { ReadOnlyNotice } from '../../components/ui/ReadOnlyNotice'
import { usePermission } from '../../lib/usePermission'

type Draft = {
  name: string
  description: string
  provider: ProviderId
  model: string
  systemPrompt: string
  temperature: number
  maxTokens: number
  tools: string[]
}

const DEFAULT_DRAFT: Draft = {
  name: '',
  description: '',
  provider: 'anthropic',
  model: 'claude-sonnet-5-5',
  systemPrompt: '',
  temperature: 0.7,
  maxTokens: 1024,
  tools: [],
}

function agentToDraft(agent: Agent): Draft {
  return {
    name: agent.name,
    description: agent.description,
    provider: agent.provider,
    model: agent.model,
    systemPrompt: agent.systemPrompt,
    temperature: agent.temperature,
    maxTokens: agent.maxTokens,
    tools: [...agent.tools],
  }
}

export default function AgentEditorPage() {
  const readOnly = !usePermission('build')
  const { id = 'new' } = useParams()
  const isNew = id === 'new'
  const navigate = useNavigate()

  const [draft, setDraft] = useState<Draft>(DEFAULT_DRAFT)
  const [savedAgent, setSavedAgent] = useState<Agent | null>(null)
  const [baseline, setBaseline] = useState(() => JSON.stringify(DEFAULT_DRAFT))
  const [loading, setLoading] = useState(!isNew)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [savedAt, setSavedAt] = useState<string | null>(null)
  const [version, setVersion] = useState<number | null>(null)
  const [conflict, setConflict] = useState(false)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [providers, setProviders] = useState<ProviderInfo[]>(FALLBACK_PROVIDERS)
  const [providersLoaded, setProvidersLoaded] = useState(false)
  const [customTools, setCustomTools] = useState<CustomTool[]>([])

  // Discovery is independent of the agent load: the form never waits on it.
  // The tool picker lists the user's own tools; a failed load just leaves built-ins only.
  useEffect(() => {
    const controller = new AbortController()
    api
      .get<CustomToolPage>(endpoints.tools.list({ limit: 100 }), controller.signal)
      .then(({ tools }) => setCustomTools(tools))
      .catch(() => undefined)
    return () => controller.abort()
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    api
      .get<ProviderList>(endpoints.providers.list, controller.signal)
      .then(({ providers: loaded }) => {
        setProviders(loaded)
        setProvidersLoaded(true)
      })
      .catch(() => undefined)
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (isNew) {
      const initial = { ...DEFAULT_DRAFT }
      setDraft(initial)
      setBaseline(JSON.stringify(initial))
      setLoading(false)
      setSavedAt(null)
      setVersion(null)
      setConflict(false)
      setSavedAgent(null)
      return
    }

    const controller = new AbortController()
    setLoading(true)
    setLoadError(null)
    api
      .get<{ agent: Agent }>(endpoints.agents.detail(id), controller.signal)
      .then(({ agent }) => {
        const loaded = agentToDraft(agent)
        setDraft(loaded)
        setBaseline(JSON.stringify(loaded))
        setSavedAt(agent.updatedAt)
        setVersion(agent.version)
        setSavedAgent(agent)
        setConflict(false)
        setLoading(false)
      })
      .catch((error) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setLoadError(apiErrorMessage(error))
        setLoading(false)
      })

    return () => controller.abort()
  }, [id, isNew])

  const dirty = useMemo(
    () => !loading && JSON.stringify(draft) !== baseline,
    [draft, baseline, loading],
  )

  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty && currentLocation.pathname !== nextLocation.pathname,
  )

  useEffect(() => {
    if (!dirty) return
    const handler = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [dirty])

  function update<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }))
    if (fieldErrors[key as string]) {
      setFieldErrors((current) => {
        const next = { ...current }
        delete next[key as string]
        return next
      })
    }
  }

  const modelOptions = useMemo(() => {
    const models = providerInfo(providers, draft.provider)?.models ?? []
    if (models.some((model) => model.id === draft.model)) return models
    // A saved model missing from the live catalog stays selectable, so saving cannot change it.
    return [{ id: draft.model, label: draft.model }, ...models]
  }, [providers, draft.provider, draft.model])

  // The run panel tests the saved agent, so it checks the saved provider's key.
  const savedProviderConfigured =
    savedAgent !== null
      ? (providerInfo(providers, savedAgent.provider)?.configured ?? !providersLoaded)
      : false

  function changeProvider(next: ProviderId) {
    const defaultModel = providerInfo(providers, next)?.defaultModel
    setDraft((current) => ({
      ...current,
      provider: next,
      model: defaultModel ?? current.model,
    }))
  }

  function toggleTool(tool: string) {
    setDraft((current) => ({
      ...current,
      tools: current.tools.includes(tool)
        ? current.tools.filter((item) => item !== tool)
        : [...current.tools, tool],
    }))
  }

  async function handleSave() {
    if (saving) return
    const name = draft.name.trim()
    if (!name) {
      setFieldErrors({ name: 'Give the agent a name.' })
      return
    }

    setSaving(true)
    setSaveError(null)
    setConflict(false)
    const payload = { ...draft, name, description: draft.description.trim() }

    try {
      if (isNew) {
        const response = await api.post<{ agent: Agent }>(endpoints.agents.create, payload)
        const saved = agentToDraft(response.agent)
        setDraft(saved)
        setBaseline(JSON.stringify(saved))
        setSavedAt(response.agent.updatedAt)
        setVersion(response.agent.version)
        setSavedAgent(response.agent)
        navigate(`/studio/agents/${response.agent.id}`, { replace: true })
      } else {
        if (version === null) return
        const response = await api.patch<{ agent: Agent }>(endpoints.agents.detail(id), {
          ...payload,
          version,
        })
        const saved = agentToDraft(response.agent)
        setDraft(saved)
        setBaseline(JSON.stringify(saved))
        setSavedAt(response.agent.updatedAt)
        setVersion(response.agent.version)
        setSavedAgent(response.agent)
      }
    } catch (error) {
      if (error instanceof ApiError && error.code === 'VERSION_CONFLICT') {
        setConflict(true)
      }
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
      await api.delete(endpoints.agents.detail(id))
      setConfirmDelete(false)
      navigate('/studio/agents', { replace: true })
    } catch (error) {
      setSaveError(apiErrorMessage(error))
      setDeleting(false)
    }
  }

  if (loading) {
    return (
      <div className="page">
        <div className="editor-skeleton" role="status" aria-label="Loading agent" />
      </div>
    )
  }

  if (loadError) {
    return (
      <div className="page">
        <div className="inline-error" role="alert">
          <p>{loadError}</p>
          <Link to="/studio/agents" className="btn-ghost btn--inline">
            Back to agents
          </Link>
        </div>
      </div>
    )
  }

  return (
    <div className="page page--editor">
      <PageHeader
        eyebrow={isNew ? 'Agents / New' : 'Agents / Edit'}
        title={isNew ? 'New agent' : draft.name || 'Untitled agent'}
        subtitle="The system prompt, model and tools this agent will use in a workflow."
        actions={
          <>
            <Link to="/studio/agents" className="btn-ghost btn--inline">
              <ArrowLeftIcon />
              Agents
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
                onClick={handleSave}
                disabled={saving || !dirty}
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
        ) : savedAt ? (
          <span className="editor-status__saved">Saved</span>
        ) : (
          <span />
        )}
        {saveError && (
          <span className="editor-status__error" role="alert">
            {saveError}
            {conflict && (
              <button
                type="button"
                className="link-button"
                onClick={() => window.location.reload()}
              >
                Reload
              </button>
            )}
          </span>
        )}
      </div>

      <form
        className="editor-form"
        onSubmit={(event) => {
          event.preventDefault()
          void handleSave()
        }}
      >
        <fieldset className="editor-fieldset" disabled={readOnly}>
          <div className="editor-row">
            <div className={fieldErrors.name ? 'field field--invalid' : 'field'}>
              <label className="field__label" htmlFor="agent-name">
                Name
              </label>
              <input
                id="agent-name"
                value={draft.name}
                onChange={(event) => update('name', event.target.value)}
                placeholder="Triage assistant"
                maxLength={120}
                disabled={saving}
              />
              {fieldErrors.name && (
                <p className="field__error" role="alert">
                  {fieldErrors.name}
                </p>
              )}
            </div>
          </div>

          <div className="editor-row">
            <div className="field">
              <label className="field__label" htmlFor="agent-provider">
                Provider
              </label>
              <select
                id="agent-provider"
                className="input"
                value={draft.provider}
                onChange={(event) => changeProvider(event.target.value as ProviderId)}
                disabled={saving}
              >
                {providers.map((provider) => (
                  <option value={provider.id} key={provider.id}>
                    {provider.label}
                    {providersLoaded && !provider.configured ? ' (no key)' : ''}
                  </option>
                ))}
              </select>
            </div>

            <div className="field">
              <label className="field__label" htmlFor="agent-model">
                Model
              </label>
              <select
                id="agent-model"
                className="input"
                value={draft.model}
                onChange={(event) => update('model', event.target.value)}
                disabled={saving}
              >
                {modelOptions.map((model) => (
                  <option value={model.id} key={model.id}>
                    {model.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="field">
            <label className="field__label" htmlFor="agent-description">
              Description
            </label>
            <input
              id="agent-description"
              value={draft.description}
              onChange={(event) => update('description', event.target.value)}
              placeholder="What is this agent for?"
              maxLength={2000}
              disabled={saving}
            />
          </div>

          <div className="field">
            <label className="field__label" htmlFor="agent-prompt">
              System prompt
            </label>
            <textarea
              id="agent-prompt"
              className="textarea textarea--mono"
              value={draft.systemPrompt}
              onChange={(event) => update('systemPrompt', event.target.value)}
              placeholder="You are a careful triage assistant. Classify each request and explain your reasoning in one sentence."
              rows={10}
              maxLength={20000}
              disabled={saving}
            />
            <p className="field__hint">{draft.systemPrompt.length.toLocaleString()} / 20,000</p>
          </div>

          <div className="editor-row">
            <div className="field">
              <label className="field__label" htmlFor="agent-temperature">
                Temperature · {draft.temperature.toFixed(1)}
              </label>
              <input
                id="agent-temperature"
                type="range"
                className="range"
                min={0}
                max={2}
                step={0.1}
                value={draft.temperature}
                onChange={(event) => update('temperature', Number(event.target.value))}
                disabled={saving}
              />
              <p className="field__hint">
                Stored for compatibility — current Claude models don't accept temperature.
              </p>
            </div>

            <div className="field">
              <label className="field__label" htmlFor="agent-tokens">
                Max tokens
              </label>
              <input
                id="agent-tokens"
                type="number"
                min={1}
                max={32000}
                value={draft.maxTokens}
                onChange={(event) => update('maxTokens', Number(event.target.value))}
                disabled={saving}
              />
            </div>
          </div>

          <AgentToolPicker
            selected={draft.tools}
            provider={providerInfo(providers, draft.provider)}
            customTools={customTools}
            disabled={saving}
            onToggle={toggleTool}
          />
        </fieldset>
      </form>

      <AgentRunPanel
        agent={savedAgent}
        dirty={dirty}
        providerConfigured={savedProviderConfigured}
      />

      {blocker.state === 'blocked' && (
        <ConfirmDialog
          title="Discard unsaved changes?"
          message="You have edits that have not been saved. Leaving now will lose them."
          confirmLabel="Discard and leave"
          onConfirm={() => blocker.proceed?.()}
          onCancel={() => blocker.reset?.()}
        />
      )}

      {confirmDelete && (
        <ConfirmDialog
          title="Delete this agent?"
          message={`"${draft.name}" will be removed. Workflows that reference it will need a new agent before they can run.`}
          confirmLabel="Delete agent"
          busy={deleting}
          onConfirm={handleDelete}
          onCancel={() => setConfirmDelete(false)}
        />
      )}
    </div>
  )
}
