import type { RunView, StepView, ToolView } from '../../workflow/runView'

const STATE_LABEL = {
  running: 'Running',
  done: 'Done',
  failed: 'Failed',
  cancelled: 'Cancelled',
} as const

function inputText(input: unknown): string {
  if (input === undefined) return ''
  return typeof input === 'string' ? input : JSON.stringify(input)
}

function ToolLine({ tool }: { tool: ToolView }) {
  const finished = tool.ok !== undefined
  return (
    <li className="wf-tool">
      <p className="wf-tool__head">
        <code>{tool.name}</code>
        {!finished && <span className="wf-tool__state">running…</span>}
        {finished && (
          <span className={tool.ok ? 'wf-tool__state is-ok' : 'wf-tool__state is-failed'}>
            {tool.ok ? 'ok' : 'failed'}
          </span>
        )}
      </p>
      {tool.input !== undefined && <pre className="wf-text">{inputText(tool.input)}</pre>}
      {tool.summary && <pre className="wf-text">{tool.summary}</pre>}
    </li>
  )
}

function Step({ step, label }: { step: StepView; label: string }) {
  return (
    <li className={`wf-step is-${step.state}`}>
      <p className="wf-step__head">
        <span className="wf-step__name">{label}</span>
        <span className="wf-step__state">{STATE_LABEL[step.state]}</span>
      </p>
      {step.texts.map((text, index) => (
        // Replies come in order and are never reordered, so the position is a stable key.
        // biome-ignore lint/suspicious/noArrayIndexKey: see above
        <pre className="wf-text" key={index}>
          {text}
        </pre>
      ))}
      {step.tools.length > 0 && (
        <ul className="wf-tools">
          {step.tools.map((tool) => (
            <ToolLine tool={tool} key={tool.id} />
          ))}
        </ul>
      )}
      {step.output !== undefined && step.texts.length === 0 && (
        <pre className="wf-text">{step.output}</pre>
      )}
    </li>
  )
}

/** The steps of a run as they happen. Model and tool text is shown as plain text, never as HTML. */
export function RunSteps({ view, labels }: { view: RunView; labels: Record<string, string> }) {
  return (
    <div className="wf-run__log" role="log" aria-live="polite">
      {view.attempts > 1 && (
        <p className="wf-run__note">
          The run was picked up again after an interruption. Steps shown again were started over.
        </p>
      )}
      <ol className="wf-steps">
        {view.steps.map((step) => (
          <Step key={step.nodeId} step={step} label={labels[step.nodeId] ?? step.nodeId} />
        ))}
      </ol>
      {view.error && (
        <p className="wf-run__error" role="alert">
          {view.error}
        </p>
      )}
      {view.output !== null && (
        <div className="wf-result">
          <p className="wf-panel__title">Output</p>
          <pre className="wf-text">{view.output}</pre>
        </div>
      )}
      {(view.tokensIn > 0 || view.tokensOut > 0) && (
        <p className="wf-run__tokens">
          {view.tokensIn.toLocaleString()} tokens in · {view.tokensOut.toLocaleString()} out
        </p>
      )}
    </div>
  )
}
