import { useRef } from 'react'
import type { ToolParam, ToolParamType } from '../../api/types'
import { PlusIcon, XIcon } from '../ui/icons'

const TYPES: ToolParamType[] = ['string', 'integer', 'number', 'boolean']
const MAX_PARAMS = 10

const EMPTY_PARAM: ToolParam = { name: '', type: 'string', description: '', required: false }

/** Editable list of the inputs a tool exposes to the model. */
export function ToolParamsEditor({
  parameters,
  onChange,
  error,
  disabled,
}: {
  parameters: ToolParam[]
  onChange: (next: ToolParam[]) => void
  error?: string
  disabled?: boolean
}) {
  // Stable row keys: an index key would move focus when a row is removed above the cursor.
  const rowKeys = useRef<string[]>([])
  function keyFor(index: number): string {
    while (rowKeys.current.length <= index) rowKeys.current.push(crypto.randomUUID())
    return rowKeys.current[index] ?? String(index)
  }

  function patch(index: number, change: Partial<ToolParam>) {
    onChange(
      parameters.map((param, position) => (position === index ? { ...param, ...change } : param)),
    )
  }

  return (
    <fieldset className="tool-params">
      <legend className="field__label">Inputs the model fills in</legend>
      {parameters.length === 0 && (
        <p className="field__hint">No inputs. The tool is called with no arguments.</p>
      )}
      {parameters.map((param, index) => (
        <div className="tool-param" key={keyFor(index)}>
          <input
            className="input"
            aria-label={`Input ${index + 1} name`}
            value={param.name}
            placeholder="order_id"
            onChange={(event) => patch(index, { name: event.target.value })}
            disabled={disabled}
          />
          <select
            className="input"
            aria-label={`Input ${index + 1} type`}
            value={param.type}
            onChange={(event) => patch(index, { type: event.target.value as ToolParamType })}
            disabled={disabled}
          >
            {TYPES.map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
          </select>
          <input
            className="input"
            aria-label={`Input ${index + 1} description`}
            value={param.description}
            placeholder="What the model should put here"
            onChange={(event) => patch(index, { description: event.target.value })}
            disabled={disabled}
          />
          <label className="tool-param__required">
            <input
              type="checkbox"
              checked={param.required}
              onChange={(event) => patch(index, { required: event.target.checked })}
              disabled={disabled}
            />
            Required
          </label>
          <button
            type="button"
            className="icon-btn"
            aria-label={`Remove input ${index + 1}`}
            onClick={() => {
              rowKeys.current.splice(index, 1)
              onChange(parameters.filter((_, position) => position !== index))
            }}
            disabled={disabled}
          >
            <XIcon />
          </button>
        </div>
      ))}
      {error && (
        <p className="field__error" role="alert">
          {error}
        </p>
      )}
      <div>
        <button
          type="button"
          className="btn-ghost btn--inline"
          onClick={() => {
            keyFor(parameters.length)
            onChange([...parameters, { ...EMPTY_PARAM }])
          }}
          disabled={disabled || parameters.length >= MAX_PARAMS}
        >
          <PlusIcon />
          Add input
        </button>
      </div>
    </fieldset>
  )
}
