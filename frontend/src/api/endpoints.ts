/**
 * Single source of truth for API paths.
 * Components and pages import from here — never hardcode URL strings.
 */
export const API_BASE = '/api'

type ListParams = { limit?: number; cursor?: string | null }

function withQuery(path: string, params: ListParams = {}): string {
  const search = new URLSearchParams()
  if (params.limit !== undefined) search.set('limit', String(params.limit))
  if (params.cursor) search.set('cursor', params.cursor)
  const query = search.toString()
  return query ? `${path}?${query}` : path
}

export const endpoints = {
  auth: {
    me: '/auth/me',
    signup: '/auth/signup',
    login: '/auth/login',
    logout: '/auth/logout',
  },
  providers: {
    list: '/providers',
  },
  account: {
    password: '/account/password',
    revokeOthers: '/account/sessions/revoke-others',
  },
  workspace: {
    detail: '/workspace',
  },
  members: {
    list: '/members',
    detail: (id: string) => `/members/${encodeURIComponent(id)}`,
  },
  invites: {
    list: '/invites',
    create: '/invites',
    detail: (id: string) => `/invites/${encodeURIComponent(id)}`,
    link: (token: string) => `/invite-links/${encodeURIComponent(token)}`,
    accept: (token: string) => `/invite-links/${encodeURIComponent(token)}/accept`,
  },
  agents: {
    list: (params?: ListParams) => withQuery('/agents', params),
    create: '/agents',
    detail: (id: string) => `/agents/${encodeURIComponent(id)}`,
    run: (id: string) => `/agents/${encodeURIComponent(id)}/run`,
  },
  tools: {
    list: (params?: ListParams) => withQuery('/tools', params),
    create: '/tools',
    detail: (id: string) => `/tools/${encodeURIComponent(id)}`,
    documents: (id: string) => `/tools/${encodeURIComponent(id)}/documents`,
    documentUrl: (id: string) => `/tools/${encodeURIComponent(id)}/documents/url`,
    document: (id: string, docId: string) =>
      `/tools/${encodeURIComponent(id)}/documents/${encodeURIComponent(docId)}`,
    reindex: (id: string, docId: string) =>
      `/tools/${encodeURIComponent(id)}/documents/${encodeURIComponent(docId)}/reindex`,
  },
  connections: {
    list: (params?: ListParams) => withQuery('/connections', params),
    create: '/connections',
    detail: (id: string) => `/connections/${encodeURIComponent(id)}`,
    tools: (id: string) => `/connections/${encodeURIComponent(id)}/tools`,
  },
  workflows: {
    list: (params?: ListParams) => withQuery('/workflows', params),
    create: '/workflows',
    detail: (id: string) => `/workflows/${encodeURIComponent(id)}`,
  },
  flows: {
    publish: (id: string) => `/flows/${encodeURIComponent(id)}/publish`,
    published: (id: string) => `/flows/${encodeURIComponent(id)}/published`,
    runs: (id: string, params?: ListParams) =>
      withQuery(`/flows/${encodeURIComponent(id)}/runs`, params),
  },
  runs: {
    detail: (id: string) => `/runs/${encodeURIComponent(id)}`,
    cancel: (id: string) => `/runs/${encodeURIComponent(id)}/cancel`,
    events: (id: string) => `/runs/${encodeURIComponent(id)}/events`,
  },
} as const
