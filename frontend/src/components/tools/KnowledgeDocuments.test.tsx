import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { KnowledgeDocument } from '../../api/types'

vi.mock('../../api/client', () => ({
  api: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
    upload: vi.fn(),
    stream: vi.fn(),
  },
  apiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : 'Something went wrong.',
}))

import { api } from '../../api/client'
import { KnowledgeDocuments } from './KnowledgeDocuments'

const READY: KnowledgeDocument = {
  id: 'doc-1',
  source: 'file',
  name: 'guide.pdf',
  mime: 'application/pdf',
  sizeBytes: 2048,
  status: 'ready',
  error: '',
  chunkCount: 4,
  createdAt: '2026-12-03T10:00:00Z',
}

beforeEach(() => {
  vi.mocked(api.get).mockReset()
  vi.mocked(api.post).mockReset()
  vi.mocked(api.delete).mockReset()
  vi.mocked(api.upload).mockReset()
})

describe('KnowledgeDocuments', () => {
  it('lists documents with status and passage counts', async () => {
    vi.mocked(api.get).mockResolvedValue({
      documents: [
        READY,
        { ...READY, id: 'doc-2', name: 'bad.pdf', status: 'failed', error: 'No text.' },
      ],
    })
    render(<KnowledgeDocuments toolId="tool-1" />)

    expect(await screen.findByText('guide.pdf')).toBeInTheDocument()
    expect(screen.getByText(/4 passages/)).toBeInTheDocument()
    expect(screen.getByText('No text.')).toBeInTheDocument()
    expect(screen.getByText('Failed')).toBeInTheDocument()
  })

  it('uploads a chosen file and refreshes the list', async () => {
    vi.mocked(api.get).mockResolvedValue({ documents: [] })
    vi.mocked(api.upload).mockResolvedValue({ document: READY })
    const user = userEvent.setup()
    render(<KnowledgeDocuments toolId="tool-1" />)

    await screen.findByText('No documents yet.')
    const file = new File(['hello'], 'notes.txt', { type: 'text/plain' })
    await user.upload(screen.getByLabelText('Upload a document'), file)

    await waitFor(() => expect(api.upload).toHaveBeenCalledTimes(1))
    const [path, form] = vi.mocked(api.upload).mock.calls[0]
    expect(path).toBe('/tools/tool-1/documents')
    expect((form as FormData).get('file')).toBe(file)
    expect(vi.mocked(api.get).mock.calls.length).toBeGreaterThan(1)
  })

  it('adds a web page by URL', async () => {
    vi.mocked(api.get).mockResolvedValue({ documents: [] })
    vi.mocked(api.post).mockResolvedValue({ document: READY })
    const user = userEvent.setup()
    render(<KnowledgeDocuments toolId="tool-1" />)

    await user.type(await screen.findByLabelText('Web page URL'), 'https://docs.example.com/a')
    await user.click(screen.getByRole('button', { name: 'Add page' }))

    expect(api.post).toHaveBeenCalledWith('/tools/tool-1/documents/url', {
      url: 'https://docs.example.com/a',
    })
  })

  it('re-indexes and deletes a document', async () => {
    vi.mocked(api.get).mockResolvedValue({ documents: [READY] })
    vi.mocked(api.post).mockResolvedValue({ document: READY })
    vi.mocked(api.delete).mockResolvedValue(undefined)
    const user = userEvent.setup()
    render(<KnowledgeDocuments toolId="tool-1" />)

    await user.click(await screen.findByRole('button', { name: 'Re-index guide.pdf' }))
    expect(api.post).toHaveBeenCalledWith('/tools/tool-1/documents/doc-1/reindex')

    await user.click(screen.getByRole('button', { name: 'Delete guide.pdf' }))
    expect(api.delete).toHaveBeenCalledWith('/tools/tool-1/documents/doc-1')
  })

  it('shows the server error when an upload is refused', async () => {
    vi.mocked(api.get).mockResolvedValue({ documents: [] })
    vi.mocked(api.upload).mockRejectedValue(new Error('Knowledge tools need an OpenAI key.'))
    const user = userEvent.setup()
    render(<KnowledgeDocuments toolId="tool-1" />)

    await screen.findByText('No documents yet.')
    await user.upload(
      screen.getByLabelText('Upload a document'),
      new File(['x'], 'a.txt', { type: 'text/plain' }),
    )

    expect(await screen.findByText('Knowledge tools need an OpenAI key.')).toBeInTheDocument()
  })
})
