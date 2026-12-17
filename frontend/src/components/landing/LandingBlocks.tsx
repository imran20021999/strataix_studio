import { Link } from 'react-router-dom'
import { useReveal } from '../../lib/useReveal'
import { ACCESS_POINTS, CAPABILITIES, FAQ, QUICK_STEPS, ROLES, STEPS, TERMINAL } from './content'
import { staggerStyle, trackPointer } from './helpers'

function Heading({
  eyebrow,
  title,
  id,
  lede,
}: {
  eyebrow: string
  title: string
  id: string
  lede?: string
}) {
  return (
    <div className="landing__heading">
      <p className="eyebrow">{eyebrow}</p>
      <h2 className="landing__h2" id={id}>
        {title}
      </h2>
      {lede ? <p className="landing__sub">{lede}</p> : null}
    </div>
  )
}

/** One pipeline node of the how-it-works diagram. */
function FlowNode({ title, sub, accent }: { title: string; sub: string; accent?: boolean }) {
  return (
    <div className={`landing__fnode${accent ? ' landing__fnode--accent' : ''}`}>
      <strong>{title}</strong>
      <span>{sub}</span>
    </div>
  )
}

/** Two lanes between nodes: a request moving right and a result moving left. */
function Wire() {
  return (
    <div className="landing__wire">
      <span className="landing__wire-label">request</span>
      <span className="landing__lane landing__lane--out">
        <i />
        <i />
      </span>
      <span className="landing__lane landing__lane--back">
        <i />
        <i />
      </span>
      <span className="landing__wire-label">result</span>
    </div>
  )
}

export function HowItWorks() {
  const ref = useReveal<HTMLElement>()
  return (
    <section
      ref={ref}
      id="how"
      className="landing__reveal landing__section"
      aria-labelledby="how-title"
    >
      <Heading
        eyebrow="How it works"
        id="how-title"
        title="One canvas. Nothing in your way."
        lede="Publish a flow and every run goes through a queue, so it can be followed live, resumed after a crash and read back later."
      />
      <div
        className="landing__flow"
        role="img"
        aria-label="A published flow goes to a worker, which calls model providers and MCP tools and streams a run trace back"
      >
        <FlowNode title="Your flow" sub="a published, immutable version" />
        <Wire />
        <FlowNode accent title="Strataix worker" sub="queues, leases and resumes runs" />
        <Wire />
        <FlowNode title="Models · MCP tools" sub="your keys, approved hosts only" />
        <span className="landing__drop" />
        <FlowNode title="Run trace" sub="steps · tool calls · tokens, live" />
      </div>
      <ol className="landing__grid landing__grid--3">
        {STEPS.map((step, i) => (
          <li
            className="landing__card"
            onPointerMove={trackPointer}
            key={step.index}
            style={staggerStyle(i)}
          >
            <span className="auth-features__index">{step.index}</span>
            <h3 className="auth-features__title">{step.title}</h3>
            <p className="auth-features__body">{step.body}</p>
          </li>
        ))}
      </ol>
    </section>
  )
}

export function Features() {
  const ref = useReveal<HTMLElement>()
  return (
    <section
      ref={ref}
      id="features"
      className="landing__reveal landing__section"
      aria-labelledby="cap-title"
    >
      <Heading eyebrow="What you get" id="cap-title" title="Built for real use" />
      <ul className="landing__grid landing__grid--3">
        {CAPABILITIES.map((item, i) => (
          <li
            className="landing__card landing__card--feature"
            onPointerMove={trackPointer}
            key={item.title}
            style={staggerStyle(i)}
          >
            <h3 className="auth-features__title">{item.title}</h3>
            <p className="auth-features__body">{item.body}</p>
          </li>
        ))}
      </ul>
    </section>
  )
}

export function Workspaces() {
  const ref = useReveal<HTMLElement>()
  return (
    <section
      ref={ref}
      id="workspaces"
      className="landing__reveal landing__section landing__split"
      aria-labelledby="ws-title"
    >
      <div>
        <p className="eyebrow">Workspaces and roles</p>
        <h2 className="landing__h2" id="ws-title">
          The first account is the owner. You invite the rest.
        </h2>
        <p className="landing__sub landing__sub--left">
          Whoever creates the workspace owns it. Owners decide what everyone else can do and invite
          people with a link, with no email server needed.
        </p>
        <ul className="landing__checks">
          {ACCESS_POINTS.map((point) => (
            <li key={point}>{point}</li>
          ))}
        </ul>
      </div>
      <div className="landing__access">
        <p className="landing__access-title">How access works</p>
        <div className="landing__chain">
          <span>Workspace</span>
          <i aria-hidden="true">→</i>
          <span>Role</span>
          <i aria-hidden="true">→</i>
          <span>Person</span>
        </div>
        <ul className="landing__roles">
          {ROLES.map((role, i) => (
            <li key={role.name} style={staggerStyle(i)}>
              <strong>{role.name}</strong>
              <span>{role.can}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}

export function QuickStart() {
  const ref = useReveal<HTMLElement>()
  return (
    <section
      ref={ref}
      id="start"
      className="landing__reveal landing__section landing__split"
      aria-labelledby="start-title"
    >
      <div>
        <p className="eyebrow">Quick start</p>
        <h2 className="landing__h2" id="start-title">
          Running in three steps
        </h2>
        <ol className="landing__steps">
          {QUICK_STEPS.map((step, i) => (
            <li key={step.title}>
              <span className="landing__step-n">{i + 1}</span>
              <div>
                <h3 className="auth-features__title">{step.title}</h3>
                <p className="auth-features__body">{step.body}</p>
              </div>
            </li>
          ))}
        </ol>
      </div>
      <div className="landing__term" aria-hidden="true">
        <div className="landing__term-bar">
          <span className="landing__dot" />
          <span className="landing__dot" />
          <span className="landing__dot" />
          <span className="landing__preview-title">terminal</span>
        </div>
        <ol>
          {TERMINAL.map((line, i) => (
            <li key={line.text} style={staggerStyle(i)}>
              {line.prompt ? <b>$</b> : null}
              {line.text}
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

export function Faq() {
  const ref = useReveal<HTMLElement>()
  return (
    <section
      ref={ref}
      id="faq"
      className="landing__reveal landing__section landing__faq"
      aria-labelledby="faq-title"
    >
      <Heading eyebrow="FAQ" id="faq-title" title="Questions people ask" />
      <div className="landing__faq-list">
        {FAQ.map((item) => (
          <details key={item.q}>
            <summary>{item.q}</summary>
            <p>{item.a}</p>
          </details>
        ))}
      </div>
    </section>
  )
}

export function FinalCta() {
  const ref = useReveal<HTMLElement>()
  return (
    <section
      ref={ref}
      className="landing__reveal landing__section landing__final"
      aria-labelledby="cta-title"
    >
      <div className="landing__final-panel">
        <h2 className="landing__h2" id="cta-title">
          Start with one agent
        </h2>
        <p className="landing__lede">
          Create a workspace, add a model key and run your first flow.
        </p>
        <div className="landing__actions">
          <Link className="btn-primary" to="/signup">
            Create an account <span aria-hidden="true">→</span>
          </Link>
          <Link className="landing__link" to="/login">
            Sign in
          </Link>
        </div>
      </div>
    </section>
  )
}

export function LandingFooter() {
  return (
    <footer className="auth__foot">
      Pre-release · v0 — <a href="https://design.strataix.in/">building in the open</a>
    </footer>
  )
}
