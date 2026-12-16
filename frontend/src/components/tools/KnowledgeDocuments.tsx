import { type ChangeEvent, type FormEvent, useCallback, useEffect, useRef, useState } from 'react'
import { api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { KnowledgeDocument } from '../../api/types'
import { SpinnerIcon, TrashIcon } from '../ui/icons'

const POLL_MS = 3000
const ACCEPT = '.pdf,.txt,.md,.markdown,.docx'

const STATUS_LABEL: Record<KnowledgeDocument['status'], string> = {
  pending: 'Indexing',
  ready: 'Ready',
  failed: 'Failed',
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

type Props = { toolId: string }

/** Upload, list, re-index and delete the documents a knowledge tool searches. */
export function KnowledgeDocuments({ toolId }: Props) {
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [url, setUrl] = useState('')
  const fileInput = useRef<HTMLInputElement>(null)

  const refresh = useCallback(async () => {
    try {
      const data = await api.get<{ documents: KnowledgeDocument[] }>(
        endpoints.tools.documents(toolId),
      )
      setDocuments(data.documents)
    } catch (caught) {
      setError(apiErrorMessage(caught))
    } finally {
      setLoading(false)
    }
  }, [toolId])

  useEffect(() => {
    void refresh()
  }, [refresh])

  const hasPending = documents.some((document) => document.status === 'pending')
  useEffect(() => {
    if (!hasPending) return
    const timer = window.setInterval(() => void refresh(), POLL_MS)
    return () => window.clearInterval(timer)
  }, [hasPending, refresh])

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      await refresh()
    } catch (caught) {
      setError(apiErrorMessage(caught))
    } finally {
      setBusy(false)
    }
  }

  async function handleFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    const form = new FormData()
    form.append('file', file)
    await run(() => api.upload(endpoints.tools.documents(toolId), form))
  }

  async function handleUrl(event: FormEvent) {
    event.preventDefault()
    const value = url.trim()
    if (!value) return
    await run(async () => {
      await api.post(endpoints.tools.documentUrl(toolId), { url: value })
      setUrl('')
    })
  }

  return (
    <section className="knowledge" aria-labelledby="knowledge-title">
      <h2 className="tools-section__title" id="knowledge-title">
        Documents
      </h2>
      <p className="tools-section__note">
        PDF, Word, text or Markdown files up to 10 MB, or a web page on the server allowlist. The
        agent searches these when it uses this tool.
      </p>

      <div className="knowledge__add">
        <input
          ref={fileInput}
          type="file"
          accept={ACCEPT}
          className="knowledge__file"
          aria-label="Upload a document"
          onChange={(event) => void handleFile(event)}
          disabled={busy}
        />
        <form className="knowledge__url" onSubmit={(event) => void handleUrl(event)}>
          <input
            className="input"
            type="url"
            placeholder="https://docs.example.com/page"
            aria-label="Web page URL"
            value={url}
            onChange={(event) => setUrl(event.target.value)}
            disabled={busy}
          />
          <button type="submit" className="btn-ghost btn--inline" disabled={busy || !url.trim()}>
            Add page
          </button>
        </form>
      </div>

      {error && (
        <p className="field__error" role="alert">
          {error}
        </p>
      )}

      {loading ? (
        <p className="tools-section__note">Loading documents…</p>
      ) : documents.length === 0 ? (
        <p className="tools-section__note">No documents yet.</p>
      ) : (
        <ul className="knowledge__list">
          {documents.map((document) => (
            <li className="knowledge__item" key={document.id}>
              <div className="knowledge__main">
                <span className="knowledge__name">{document.name}</span>
                <span className="knowledge__meta">
                  {formatSize(document.sizeBytes)}
                  {document.status === 'ready' && ` · ${document.chunkCount} passages`}
                </span>
                {document.status === 'failed' && document.error && (
                  <span className="field__error">{document.error}</span>
                )}
              </div>
              <span className={`badge knowledge__status knowledge__status--${document.status}`}>
                {document.status === 'pending' && <SpinnerIcon size={12} />}
                {STATUS_LABEL[document.status]}
              </span>
              <button
                type="button"
                className="btn-ghost btn--inline"
                onClick={() =>
                  void run(() => api.post(endpoints.tools.reindex(toolId, document.id)))
                }
                disabled={busy || document.status === 'pending'}
                aria-label={`Re-index ${document.name}`}
              >
                Re-index
              </button>
              <button
                type="button"
                className="btn-ghost btn--inline btn--danger-text"
                onClick={() =>
                  void run(() => api.delete(endpoints.tools.document(toolId, document.id)))
                }
                disabled={busy}
                aria-label={`Delete ${document.name}`}
              >
                <TrashIcon />
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
