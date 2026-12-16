import { NODE_LABELS } from '../../../shared/graph'
import type { WorkflowNode, WorkflowNodeData } from '../../workflow/types'
import type { WorkspaceData } from '../../workflow/useWorkspace'
import { AgentFields } from './AgentFields'
import { McpToolFields } from './McpToolFields'
import { TemplateField } from './TemplateField'

export function Inspector({
  node,
  steps,
  workspace,
  onChange,
  onDelete,
}: {
  node: WorkflowNode | undefined
  /** Ids of the other steps whose output a placeholder may use. */
  steps: string[]
  workspace: WorkspaceData
  onChange: (patch: Partial<WorkflowNodeData>) => void
  onDelete: () => void
}) {
  if (!node) {
    return (
      <aside className="wf-inspector" aria-label="Node inspector">
        <p className="wf-panel__title">Inspector</p>
        <p className="wf-inspector__empty">
          Select a step to edit it. Connect steps by dragging from one handle to another, in one
          line from Input to Output.
        </p>
      </aside>
    )
  }

  return (
    <aside className="wf-inspector" aria-label="Node inspector">
      <div className="wf-inspector__head">
        <p className="wf-panel__title">Inspector</p>
        <span className={`badge badge--node badge--node-${node.type}`}>
          {NODE_LABELS[node.type]}
        </span>
      </div>

      <div className="field">
        <label className="field__label" htmlFor="node-label">
          Label
        </label>
        <input
          id="node-label"
          value={node.data.label ?? ''}
          onChange={(event) => onChange({ label: event.target.value })}
          placeholder={NODE_LABELS[node.type]}
          maxLength={120}
        />
        <p className="field__hint">
          Id: <code>{node.id}</code>
        </p>
      </div>

      {node.type === 'agent' && (
        <AgentFields data={node.data} workspace={workspace} steps={steps} onChange={onChange} />
      )}
      {node.type === 'mcp_tool' && (
        <McpToolFields key={node.id} data={node.data} workspace={workspace} onChange={onChange} />
      )}
      {node.type === 'output' && (
        <TemplateField
          id="node-value"
          label="Result"
          value={node.data.value ?? ''}
          onChange={(value) => onChange({ value })}
          steps={steps}
          hint="What the run returns."
        />
      )}

      <div className="field">
        <label className="field__label" htmlFor="node-note">
          Note
        </label>
        <textarea
          id="node-note"
          className="textarea"
          rows={2}
          value={node.data.note ?? ''}
          onChange={(event) => onChange({ note: event.target.value })}
          placeholder="Optional context for whoever reads this flow."
          maxLength={2000}
        />
      </div>

      <button type="button" className="btn-ghost btn--inline btn--danger-text" onClick={onDelete}>
        Delete step
      </button>
    </aside>
  )
}
