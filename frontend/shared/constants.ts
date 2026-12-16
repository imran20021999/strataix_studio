import type { ProviderId, ProviderInfo } from '../src/api/types'

/** Mirrors backend/app/providers.py. Used only when /api/providers is unavailable. */
export const PROVIDER_IDS = ['anthropic', 'deepseek', 'openai', 'google', 'mistral'] as const

export const PROVIDER_LABELS: Record<ProviderId, string> = {
  anthropic: 'Anthropic',
  deepseek: 'DeepSeek',
  openai: 'OpenAI',
  google: 'Google Gemini',
  mistral: 'Mistral',
}

export const FALLBACK_PROVIDERS: ProviderInfo[] = [
  {
    id: 'anthropic',
    label: PROVIDER_LABELS.anthropic,
    configured: false,
    models: ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5'].map(hint),
    defaultModel: 'claude-sonnet-5-5',
    hostedTools: ['code_interpreter', 'web_search'],
  },
  {
    id: 'deepseek',
    label: PROVIDER_LABELS.deepseek,
    configured: false,
    models: ['deepseek-flash', 'deepseek-v4-pro'].map(hint),
    defaultModel: 'deepseek-flash',
  },
  {
    id: 'openai',
    label: PROVIDER_LABELS.openai,
    configured: false,
    models: ['gpt-5.4', 'gpt-5.4-mini', 'gpt-4o'].map(hint),
    defaultModel: 'gpt-5.4',
  },
  {
    id: 'google',
    label: PROVIDER_LABELS.google,
    configured: false,
    models: ['gemini-2.5-pro', 'gemini-2.5-flash'].map(hint),
    defaultModel: 'gemini-2.5-pro',
  },
  {
    id: 'mistral',
    label: PROVIDER_LABELS.mistral,
    configured: false,
    models: ['mistral-large-latest', 'mistral-medium-latest', 'mistral-small-latest'].map(hint),
    defaultModel: 'mistral-large-latest',
  },
]

function hint(id: string): { id: string; label: string } {
  return { id, label: id }
}

export function providerInfo(
  providers: readonly ProviderInfo[],
  id: ProviderId,
): ProviderInfo | undefined {
  return providers.find((provider) => provider.id === id)
}

export const TOOL_IDS = ['web_search', 'http_request', 'code_interpreter', 'retrieval'] as const

export type ToolId = (typeof TOOL_IDS)[number]

export const TOOL_LABELS: Record<ToolId, string> = {
  web_search: 'Web search',
  http_request: 'HTTP request',
  code_interpreter: 'Code interpreter',
  retrieval: 'Knowledge retrieval',
}
