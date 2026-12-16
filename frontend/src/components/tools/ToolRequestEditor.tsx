import type { ToolMethod } from '../../api/types'
import { TOOL_METHODS } from '../../lib/toolRequest'

/** The HTTP method, fixed headers and JSON body a tool sends. */
export function ToolRequestEditor({
  method,
  headersText,
  bodyText,
  errors,
  disabled,
  onMethodChange,
  onHeadersChange,
  onBodyChange,
}: {
  method: ToolMethod
  headersText: string
  bodyText: string
  errors: Record<string, string>
  disabled?: boolean
  onMethodChange: (next: ToolMethod) => void
  onHeadersChange: (next: string) => void
  onBodyChange: (next: string) => void
}) {
  return (
    <fieldset className="tool-request">
      <legend className="field__label">Request</legend>

      <div className="field">
        <label className="field__label" htmlFor="tool-method">
          Method
        </label>
        <select
          id="tool-method"
          className="input"
          value={method}
          onChange={(event) => onMethodChange(event.target.value as ToolMethod)}
          disabled={disabled}
        >
          {TOOL_METHODS.map((option) => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
        </select>
        {errors.method && (
          <p className="field__error" role="alert">
            {errors.method}
          </p>
        )}
      </div>

      <div className="field">
        <label className="field__label" htmlFor="tool-headers">
          Headers
        </label>
        <textarea
          id="tool-headers"
          className="textarea"
          rows={3}
          value={headersText}
          onChange={(event) => onHeadersChange(event.target.value)}
          disabled={disabled}
          maxLength={4000}
          placeholder={'Authorization: Bearer your-api-key\nAccept: application/json'}
        />
        <p className="field__hint">
          One header per line as Name: value. Values are encrypted and never shown again: leave
          ******** to keep a saved value. A new host needs the values again. The model never sees
          them.
        </p>
        {errors.headers && (
          <p className="field__error" role="alert">
            {errors.headers}
          </p>
        )}
      </div>

      <div className="field">
        <label className="field__label" htmlFor="tool-body">
          Body (JSON)
        </label>
        <textarea
          id="tool-body"
          className="textarea"
          rows={6}
          value={bodyText}
          onChange={(event) => onBodyChange(event.target.value)}
          disabled={disabled}
          maxLength={8192}
          placeholder={'{\n  "order_id": "{order_id}",\n  "reason": "{reason}"\n}'}
        />
        <p className="field__hint">
          Only POST, PUT and PATCH send a body. A value that is exactly {'{input_name}'} is replaced
          by the input the model supplies, keeping its type.
        </p>
        {errors.body && (
          <p className="field__error" role="alert">
            {errors.body}
          </p>
        )}
      </div>
    </fieldset>
  )
}
