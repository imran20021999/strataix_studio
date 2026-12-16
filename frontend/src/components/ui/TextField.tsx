import type { InputHTMLAttributes, ReactNode } from 'react'
import { EyeIcon, EyeOffIcon } from './icons'

type TextFieldProps = {
  id: string
  label: string
  error?: string
  hint?: string
  /** Extra classes on the field wrapper (e.g. `field--password`). */
  fieldClassName?: string
  /** Optional control rendered inside the input row (e.g. a reveal button). */
  trailing?: ReactNode
} & Omit<InputHTMLAttributes<HTMLInputElement>, 'id'>

/** Labelled input with validation messaging, shared by all forms. */
export function TextField({
  id,
  label,
  error,
  hint,
  fieldClassName,
  trailing,
  ...inputProps
}: TextFieldProps) {
  const errorId = `${id}-error`
  const classes = ['field', fieldClassName, error ? 'field--invalid' : ''].filter(Boolean).join(' ')

  return (
    <div className={classes}>
      <label className="field__label" htmlFor={id}>
        {label}
      </label>
      <div className="field__control">
        <input
          id={id}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? errorId : undefined}
          {...inputProps}
        />
        {trailing}
      </div>
      {hint && <p className="field__hint">{hint}</p>}
      {error && (
        <p className="field__error" id={errorId} role="alert">
          {error}
        </p>
      )}
    </div>
  )
}

/** Show/hide control for password fields. */
export function PasswordReveal({
  visible,
  disabled,
  onToggle,
}: {
  visible: boolean
  disabled?: boolean
  onToggle: () => void
}) {
  return (
    <button
      type="button"
      className="field__reveal"
      onClick={onToggle}
      aria-label={visible ? 'Hide password' : 'Show password'}
      aria-pressed={visible}
      disabled={disabled}
    >
      {visible ? <EyeOffIcon /> : <EyeIcon />}
    </button>
  )
}
