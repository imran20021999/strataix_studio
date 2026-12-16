import { useRef } from 'react'

/**
 * A text box whose placeholders can be inserted with a click: `{{input}}` and the output of any
 * earlier step. Plain substitution only; nothing typed here is ever evaluated.
 */
export function TemplateField({
  id,
  label,
  value,
  onChange,
  steps,
  rows = 3,
  hint,
}: {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  /** Ids of the steps whose output may be used. */
  steps: string[]
  rows?: number
  hint?: string
}) {
  const box = useRef<HTMLTextAreaElement>(null)
  // Where the caret was last; until the box has been used, a placeholder goes on the end.
  const caret = useRef<{ start: number; end: number } | null>(null)

  function remember(element: HTMLTextAreaElement) {
    caret.current = { start: element.selectionStart, end: element.selectionEnd }
  }

  function insert(token: string) {
    const { start, end } = caret.current ?? { start: value.length, end: value.length }
    onChange(`${value.slice(0, start)}${token}${value.slice(end)}`)
    caret.current = { start: start + token.length, end: start + token.length }
    box.current?.focus()
  }

  return (
    <div className="field">
      <label className="field__label" htmlFor={id}>
        {label}
      </label>
      <textarea
        id={id}
        ref={box}
        className="textarea"
        rows={rows}
        value={value}
        maxLength={20_000}
        onChange={(event) => onChange(event.target.value)}
        onSelect={(event) => remember(event.currentTarget)}
        onBlur={(event) => remember(event.currentTarget)}
      />
      <fieldset className="wf-chips" aria-label={`Insert into ${label}`}>
        <button type="button" className="wf-chip" onClick={() => insert('{{input}}')}>
          input
        </button>
        {steps.map((step) => (
          <button
            type="button"
            className="wf-chip"
            key={step}
            onClick={() => insert(`{{nodes.${step}}}`)}
          >
            {step}
          </button>
        ))}
      </fieldset>
      {hint && <p className="field__hint">{hint}</p>}
    </div>
  )
}
