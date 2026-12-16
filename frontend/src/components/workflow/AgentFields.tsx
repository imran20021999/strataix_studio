import { providerInfo } from '../../../shared/constants'
import type { AgentSource } from '../../../shared/graph'
import type { WorkflowNodeData } from '../../workflow/types'
import type { WorkspaceData } from '../../workflow/useWorkspace'
import { StepToolsPicker } from './StepToolsPicker'
import { TemplateField } from './TemplateField'

type Props = {
  data: WorkflowNodeData
  workspace: WorkspaceData
  /** Ids of the steps that may be used in placeholders. */
  steps: string[]
  onChange: (patch: Partial<WorkflowNodeData>) => void
}

function SavedAgent({ data, workspace, steps, onChange }: Props) {
  return (
    <>
      <div className="field">
        <label className="field__label" htmlFor="node-agent">
          Agent
        </label>
        <select
          id="node-agent"
          className="input"
          value={data.agentId ?? ''}
          onChange={(event) => {
            const agentId = event.target.value || undefined
            const agent = workspace.agents.find((item) => item.id === agentId)
            onChange({ agentId, agentName: agent?.name })
          }}
        >
          <option value="">Choose an agent…</option>
          {workspace.agents.map((agent) => (
            <option value={agent.id} key={agent.id}>
              {agent.name}
            </option>
          ))}
        </select>
        <p className="field__hint">
          {workspace.agents.length === 0
            ? 'No agents yet. Create one in the Agents section.'
            : 'A copy of the agent is saved when you publish. Publish again to pick up later edits.'}
        </p>
      </div>
      <TemplateField
        id="node-prompt"
        label="Prompt"
        value={data.prompt ?? ''}
        onChange={(prompt) => onChange({ prompt })}
        steps={steps}
      />
    </>
  )
}

function InlineAgent({ data, workspace, steps, onChange }: Props) {
  const keys = workspace.connections.filter((item) => item.kind === 'llm')
  const key = keys.find((item) => item.id === data.connectionId)
  const known = key?.provider ? (providerInfo(workspace.providers, key.provider)?.models ?? []) : []
  const models = known.some((model) => model.id === data.model)
    ? known
    : data.model
      ? [{ id: data.model, label: data.model }, ...known]
      : known

  return (
    <>
      <div className="field">
        <label className="field__label" htmlFor="node-key">
          Model key
        </label>
        <select
          id="node-key"
          className="input"
          value={data.connectionId ?? ''}
          onChange={(event) => {
            const next = keys.find((item) => item.id === event.target.value)
            const info = next?.provider
              ? providerInfo(workspace.providers, next.provider)
              : undefined
            onChange({ connectionId: event.target.value || undefined, model: info?.defaultModel })
          }}
        >
          <option value="">Choose a key…</option>
          {keys.map((item) => (
            <option value={item.id} key={item.id}>
              {item.name}
            </option>
          ))}
        </select>
        {keys.length === 0 && (
          <p className="field__hint">Add a model key on the Connections page first.</p>
        )}
      </div>
      <div className="field">
        <label className="field__label" htmlFor="node-model">
          Model
        </label>
        <select
          id="node-model"
          className="input"
          value={data.model ?? ''}
          disabled={!key}
          onChange={(event) => onChange({ model: event.target.value || undefined })}
        >
          <option value="">Choose a model…</option>
          {models.map((model) => (
            <option value={model.id} key={model.id}>
              {model.label}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label className="field__label" htmlFor="node-system">
          System prompt
        </label>
        <textarea
          id="node-system"
          className="textarea"
          rows={3}
          maxLength={20_000}
          value={data.systemPrompt ?? ''}
          onChange={(event) => onChange({ systemPrompt: event.target.value })}
        />
      </div>
      <TemplateField
        id="node-prompt"
        label="Prompt"
        value={data.prompt ?? ''}
        onChange={(prompt) => onChange({ prompt })}
        steps={steps}
      />
      <div className="field">
        <label className="field__label" htmlFor="node-max-tokens">
          Max tokens
        </label>
        <input
          id="node-max-tokens"
          type="number"
          min={1}
          max={32000}
          value={data.maxTokens ?? ''}
          placeholder="1024"
          onChange={(event) =>
            onChange({ maxTokens: event.target.value ? Number(event.target.value) : undefined })
          }
        />
      </div>
      <StepToolsPicker
        servers={workspace.connections.filter((item) => item.kind === 'mcp')}
        picked={data.tools ?? []}
        onChange={(tools) => onChange({ tools })}
      />
    </>
  )
}

export function AgentFields(props: Props) {
  const source: AgentSource = props.data.agentSource ?? 'saved'
  return (
    <>
      <fieldset className="wf-choice">
        <legend className="field__label">Agent</legend>
        {(['saved', 'inline'] as const).map((value) => (
          <label className="wf-check" key={value}>
            <input
              type="radio"
              name="agent-source"
              checked={source === value}
              onChange={() => props.onChange({ agentSource: value })}
            />
            <span>{value === 'saved' ? 'A saved agent' : 'Set up here'}</span>
          </label>
        ))}
      </fieldset>
      {source === 'saved' ? <SavedAgent {...props} /> : <InlineAgent {...props} />}
    </>
  )
}
