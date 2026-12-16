/**
 * Marketing panel shown beside the auth card. It names the product (Strataix AI Studio)
 * and explains what sign-in unlocks, written in the design system's mono/eyebrow voice.
 */
const FEATURES = [
  {
    index: '01',
    title: 'Agents',
    body: 'Pick a model, write the system prompt, attach tools.',
  },
  {
    index: '02',
    title: 'Workflows',
    body: 'Drag nodes onto the canvas and connect the graph.',
  },
  {
    index: '03',
    title: 'Runs',
    body: 'Publish a flow, run it and follow every step live.',
  },
]

export function StudioIntro() {
  return (
    <aside className="auth-aside" aria-label="About Strataix AI Studio">
      <p className="eyebrow">Strataix AI Studio</p>
      <h2 className="auth-aside__title">
        Build agents.
        <br />
        Wire them into <span className="auth-aside__accent">workflows</span>.
      </h2>
      <p className="auth-aside__lede">
        A visual workspace for composing model-backed agents into runnable graphs — design the
        canvas, press run, read the trace.
      </p>

      <div className="auth-diagram" aria-hidden="true">
        <span className="auth-diagram__node auth-diagram__node--start">Input</span>
        <span className="auth-diagram__link" />
        <span className="auth-diagram__node">Agent</span>
        <span className="auth-diagram__link" />
        <span className="auth-diagram__node auth-diagram__node--out">Output</span>
      </div>

      <ol className="auth-features">
        {FEATURES.map((feature) => (
          <li className="auth-features__item" key={feature.index}>
            <span className="auth-features__index">{feature.index}</span>
            <div>
              <h3 className="auth-features__title">{feature.title}</h3>
              <p className="auth-features__body">{feature.body}</p>
            </div>
          </li>
        ))}
      </ol>

      <p className="auth-aside__note">
        <span className="auth-aside__dot" aria-hidden="true" />
        Agent test runs and published flows both call your chosen provider.
      </p>
    </aside>
  )
}
