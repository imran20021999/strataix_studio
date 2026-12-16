import { Link } from 'react-router-dom'
import { TOOL_IDS, TOOL_LABELS } from '../../../shared/constants'
import type { CustomTool, ProviderInfo } from '../../api/types'
import { customToolRef } from '../../lib/tools'

function ToolOption({
  value,
  name,
  detail,
  checked,
  disabled,
  onToggle,
}: {
  value: string
  name: string
  detail: string
  checked: boolean
  disabled: boolean
  onToggle: (value: string) => void
}) {
  return (
    <label className="tool-option">
      <input
        type="checkbox"
        checked={checked}
        onChange={() => onToggle(value)}
        disabled={disabled}
      />
      <span className="tool-option__text">
        <span className="tool-option__name">{name}</span>
        <span className="tool-option__id">{detail}</span>
      </span>
    </label>
  )
}

/** Built-in tools the model provider must run itself; they need provider support. */
const HOSTED_TOOLS: readonly string[] = ['web_search', 'code_interpreter']

/** Why a built-in tool can't run with this provider, or null when it can. */
export function unavailableReason(tool: string, provider: ProviderInfo | undefined): string | null {
  if (!HOSTED_TOOLS.includes(tool) || !provider) return null
  if (provider.hostedTools?.includes(tool)) return null
  return `Not available with ${provider.label} models`
}

/** Built-in and user-defined tools an agent may use in its runs. */
export function AgentToolPicker({
  selected,
  provider,
  customTools,
  disabled,
  onToggle,
}: {
  selected: string[]
  provider?: ProviderInfo
  customTools: CustomTool[]
  disabled: boolean
  onToggle: (value: string) => void
}) {
  return (
    <fieldset className="tool-fieldset">
      <legend className="field__label">Tools</legend>
      <div className="tool-grid">
        {TOOL_IDS.map((tool) => {
          const reason = unavailableReason(tool, provider)
          const checked = selected.includes(tool)
          return (
            <ToolOption
              key={tool}
              value={tool}
              name={TOOL_LABELS[tool]}
              detail={reason ?? tool}
              checked={checked}
              // An unavailable tool can still be cleared, but not newly chosen.
              disabled={disabled || (reason !== null && !checked)}
              onToggle={onToggle}
            />
          )
        })}
        {customTools.map((tool) => (
          <ToolOption
            key={tool.id}
            value={customToolRef(tool.id)}
            name={tool.name}
            detail="Your tool"
            checked={selected.includes(customToolRef(tool.id))}
            disabled={disabled}
            onToggle={onToggle}
          />
        ))}
      </div>
      <p className="field__hint">
        Add or change your own tools in <Link to="/studio/tools">Tools</Link>.
      </p>
    </fieldset>
  )
}
