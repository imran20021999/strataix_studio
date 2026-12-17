import { CANVAS_LINKS, CANVAS_NODES, TRACE } from './content'
import { staggerStyle } from './helpers'

/** Illustration of the studio: the flow canvas with a live run trace and two floating status chips. */
export function HeroMock() {
  return (
    <div className="landing__mock" aria-hidden="true">
      <div className="landing__canvas">
        <div className="landing__canvas-bar">
          <span className="landing__dot" />
          <span className="landing__dot" />
          <span className="landing__dot" />
          <span className="landing__preview-title">Flow · ticket triage</span>
          <span className="landing__version">v3 published</span>
          <span className="landing__run">▶ Run</span>
        </div>
        <div className="landing__canvas-board">
          <svg className="landing__links" viewBox="0 0 560 520" preserveAspectRatio="none">
            <title>Flow links</title>
            {CANVAS_LINKS.map((d, i) => (
              <g key={d}>
                <path className="landing__link-base" d={d} />
                <path className="landing__link-flow" d={d} style={staggerStyle(i)} />
              </g>
            ))}
          </svg>
          {CANVAS_NODES.map((node, i) => (
            <div
              className={`landing__node landing__node--${node.kind}`}
              style={{ ...staggerStyle(i), left: `${node.x}%`, top: `${node.y}%` }}
              key={node.title}
            >
              <span className="landing__node-kind">{node.kind}</span>
              <span className="landing__node-title">{node.title}</span>
              <span className="landing__node-sub">{node.sub}</span>
            </div>
          ))}
        </div>
        <div className="landing__trace-head">
          <span>Run · example</span>
          <span className="landing__live">live</span>
        </div>
        <ol className="landing__trace">
          {TRACE.map((line, i) => (
            <li key={line.label} style={staggerStyle(i)}>
              <span className="landing__trace-kind">{line.kind}</span>
              <span className="landing__trace-label">{line.label}</span>
              <span className="landing__trace-meta">{line.meta}</span>
            </li>
          ))}
        </ol>
      </div>
      <div className="landing__chip landing__chip--a">
        <strong>✓ Run succeeded</strong>
        <span>4 steps · 1.8 s</span>
      </div>
      <div className="landing__chip landing__chip--b">
        <strong>Tool call</strong>
        <span>search_tickets · MCP</span>
      </div>
    </div>
  )
}
