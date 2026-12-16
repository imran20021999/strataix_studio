import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { Agent, Workflow } from '../../api/types'
import { useAuth } from '../../auth/AuthContext'
import { BotIcon, PlusIcon, WorkflowIcon } from '../../components/ui/icons'
import { PageHeader } from '../../components/ui/PageHeader'
import { usePermission } from '../../lib/usePermission'

export default function OverviewPage() {
  const { user } = useAuth()
  const canBuild = usePermission('build')
  const [counts, setCounts] = useState<{ agents: number; workflows: number } | null>(null)

  useEffect(() => {
    let cancelled = false
    Promise.all([
      api.get<{ agents: Agent[] }>(endpoints.agents.list()),
      api.get<{ workflows: Workflow[] }>(endpoints.workflows.list()),
    ])
      .then(([agentData, workflowData]) => {
        if (!cancelled) {
          setCounts({ agents: agentData.agents.length, workflows: workflowData.workflows.length })
        }
      })
      .catch(() => {
        if (!cancelled) setCounts({ agents: 0, workflows: 0 })
      })
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <div className="page">
      <PageHeader
        eyebrow="Studio"
        title="Your workspace"
        subtitle={user ? `Signed in as ${user.email}` : undefined}
        actions={
          <>
            <Link className="btn-ghost btn--inline" to="/studio/workflows">
              <WorkflowIcon />
              Workflows
            </Link>
            {canBuild && (
              <Link className="btn-primary btn--inline" to="/studio/agents/new">
                <PlusIcon />
                New agent
              </Link>
            )}
          </>
        }
      />

      <div className="stat-grid">
        <Link to="/studio/agents" className="stat-card">
          <span className="stat-card__icon" aria-hidden="true">
            <BotIcon size={22} />
          </span>
          <span className="stat-card__value">{counts ? counts.agents : '—'}</span>
          <span className="stat-card__label">Agents</span>
          <span className="stat-card__hint">
            Configured personas with a model, prompt and tools.
          </span>
        </Link>
        <Link to="/studio/workflows" className="stat-card">
          <span className="stat-card__icon" aria-hidden="true">
            <WorkflowIcon size={22} />
          </span>
          <span className="stat-card__value">{counts ? counts.workflows : '—'}</span>
          <span className="stat-card__label">Workflows</span>
          <span className="stat-card__hint">
            Visual pipelines that connect agents, tools and outputs.
          </span>
        </Link>
      </div>

      <section className="studio-hint">
        <p className="eyebrow">How it fits together</p>
        <p>
          Build an <strong>agent</strong> with a prompt and tools, pick a provider and model, then
          test-run it from the editor. Chain agents and MCP tools on a <strong>workflow</strong>{' '}
          canvas, publish it and run it; the steps stream in as they happen. Both use any provider
          with a key on the Connections page.
        </p>
      </section>
    </div>
  )
}
