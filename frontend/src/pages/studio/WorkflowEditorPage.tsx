import { useEffect, useMemo } from 'react'
import { Link, useBlocker, useParams } from 'react-router-dom'
import { nodeLabel } from '../../../shared/graph'
import { ArrowLeftIcon, SaveIcon, WorkflowIcon } from '../../components/ui/icons'
import { ConfirmDialog } from '../../components/ui/Modal'
import { WorkflowCanvas } from '../../components/workflow/Canvas'
import { Inspector } from '../../components/workflow/Inspector'
import { NodePalette } from '../../components/workflow/NodePalette'
import { RunPanel } from '../../components/workflow/RunPanel'
import { usePermission } from '../../lib/usePermission'
import { orderedPath } from '../../workflow/graph'
import { useFlowDraft } from '../../workflow/useFlowDraft'
import { useFlowPublish } from '../../workflow/useFlowPublish'
import { useFlowRun } from '../../workflow/useFlowRun'
import { useWorkspace } from '../../workflow/useWorkspace'

export default function WorkflowEditorPage() {
  const readOnly = !usePermission('build')
  const { id = '' } = useParams()
  const workspace = useWorkspace()
  const draft = useFlowDraft(id)
  const publish = useFlowPublish({
    id,
    graph: draft.graph,
    workspace,
    dirty: draft.dirty,
    save: draft.save,
  })
  const run = useFlowRun(id)

  const { dirty, save, showRunStates, showAgentNames } = draft
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty && currentLocation.pathname !== nextLocation.pathname,
  )

  useEffect(() => {
    if (!dirty) return
    const handler = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [dirty])

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 's') {
        event.preventDefault()
        void save()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [save])

  useEffect(() => showRunStates(run.states), [run.states, showRunStates])

  const agentNames = useMemo(
    () => Object.fromEntries(workspace.agents.map((agent) => [agent.id, agent.name])),
    [workspace.agents],
  )
  useEffect(() => {
    if (!draft.loading) showAgentNames(agentNames)
  }, [agentNames, draft.loading, showAgentNames])

  const labels = useMemo(
    () => Object.fromEntries(draft.graph.nodes.map((node) => [node.id, nodeLabel(node)])),
    [draft.graph.nodes],
  )
  // Steps whose output a placeholder in the selected step may use: those before it on the line.
  const earlierSteps = useMemo(() => {
    const path = orderedPath(draft.graph)
    const at = path?.findIndex((node) => node.id === draft.selectedId) ?? -1
    if (!path || at < 0) {
      return draft.graph.nodes
        .filter(
          (node) => node.id !== draft.selectedId && node.type !== 'input' && node.type !== 'output',
        )
        .map((node) => node.id)
    }
    return path
      .slice(0, at)
      .filter((node) => node.type !== 'input')
      .map((node) => node.id)
  }, [draft.graph, draft.selectedId])

  if (draft.loading) {
    return (
      <div className="page">
        <div className="editor-skeleton" role="status" aria-label="Loading workflow" />
      </div>
    )
  }

  if (draft.loadError) {
    return (
      <div className="page">
        <div className="inline-error" role="alert">
          <p>{draft.loadError}</p>
          <Link to="/studio/workflows" className="btn-ghost btn--inline">
            Back to workflows
          </Link>
        </div>
      </div>
    )
  }

  const publishLabel = publish.state === 'current' ? 'Published' : 'Publish'

  return (
    <div className="workflow-page">
      <header className="wf-header">
        <div className="wf-header__left">
          <Link to="/studio/workflows" className="icon-btn" aria-label="Back to workflows">
            <ArrowLeftIcon />
          </Link>
          <input
            className="wf-header__name"
            value={draft.name}
            onChange={(event) => draft.setName(event.target.value)}
            aria-label="Workflow name"
            readOnly={readOnly}
            maxLength={120}
          />
          {dirty && <span className="wf-header__dirty">Unsaved changes</span>}
          {!dirty && <span className="wf-header__saved">Saved</span>}
          {publish.version && (
            <span className="wf-header__version">
              Published v{publish.version.version}
              {publish.state === 'changed' && ' · canvas has changes'}
            </span>
          )}
        </div>
        <div className="wf-header__actions">
          {draft.saveError && (
            <span className="wf-header__error" role="alert">
              {draft.saveError}
              {draft.conflict && (
                <button
                  type="button"
                  className="link-button"
                  onClick={() => window.location.reload()}
                >
                  Reload
                </button>
              )}
            </span>
          )}
          {!readOnly && (
            <>
              <button
                type="button"
                className="btn-ghost btn--inline"
                onClick={() => void save()}
                disabled={draft.saving || !dirty}
              >
                <SaveIcon />
                {draft.saving ? 'Saving…' : 'Save'}
              </button>
              <button
                type="button"
                className="btn-primary btn--inline"
                onClick={() => void publish.publish()}
                disabled={
                  publish.publishing || publish.state === 'loading' || publish.state === 'current'
                }
              >
                <WorkflowIcon />
                {publish.publishing ? 'Publishing…' : publishLabel}
              </button>
            </>
          )}
        </div>
      </header>

      {readOnly && (
        <p className="studio__readonly" role="status">
          You have read-only access: you can run this flow but not change or publish it.
        </p>
      )}

      {draft.dropped.length > 0 && (
        <p className="wf-notice" role="status">
          This draft used steps that no longer exist ({draft.dropped.join(', ')}). They were
          removed; save to keep the change.
        </p>
      )}

      <div className="wf-body">
        <NodePalette onAdd={draft.addNode} />

        <div className="wf-main">
          <WorkflowCanvas
            nodes={draft.nodes}
            edges={draft.edges}
            onNodesChange={draft.onNodesChange}
            onEdgesChange={draft.onEdgesChange}
            onConnect={draft.connect}
            onSelectionChange={draft.setSelectedId}
            isValidConnection={draft.isValidConnection}
          />
          <RunPanel
            publishState={publish.state}
            publishedVersion={publish.version?.version ?? null}
            watched={run.watched}
            view={run.view}
            running={run.running}
            starting={run.starting}
            error={run.error ?? publish.error}
            issues={publish.issues}
            history={run.history}
            hasMore={run.hasMore}
            labels={labels}
            onRun={(input) => void run.start(input, publish.version?.version ?? null)}
            onPublish={() => void publish.publish()}
            onCancel={() => void run.cancel()}
            onClear={run.clear}
            onOpen={run.open}
            onLoadMore={() => void run.loadMore()}
            onSelectIssue={(nodeId) => draft.selectNode(nodeId)}
          />
        </div>

        <Inspector
          node={draft.selectedNode}
          steps={earlierSteps}
          workspace={workspace}
          onChange={draft.updateSelected}
          onDelete={draft.deleteSelected}
        />
      </div>

      {blocker.state === 'blocked' && (
        <ConfirmDialog
          title="Discard unsaved changes?"
          message="This workflow has changes that have not been saved. Leaving now will lose them."
          confirmLabel="Discard and leave"
          onConfirm={() => blocker.proceed?.()}
          onCancel={() => blocker.reset?.()}
        />
      )}
    </div>
  )
}
