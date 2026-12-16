import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import type { ProviderInfo } from '../../api/types'
import { AgentToolPicker, unavailableReason } from './AgentToolPicker'

const anthropic: ProviderInfo = {
  id: 'anthropic',
  label: 'Anthropic',
  configured: true,
  models: [],
  defaultModel: 'claude-sonnet-5-5',
  hostedTools: ['code_interpreter', 'web_search'],
}
const deepseek: ProviderInfo = {
  id: 'deepseek',
  label: 'DeepSeek',
  configured: true,
  models: [],
  defaultModel: 'deepseek-flash',
  hostedTools: [],
}

function renderPicker(provider: ProviderInfo, selected: string[] = []) {
  render(
    <MemoryRouter>
      <AgentToolPicker
        selected={selected}
        provider={provider}
        customTools={[]}
        disabled={false}
        onToggle={vi.fn()}
      />
    </MemoryRouter>,
  )
  return screen.getByRole('checkbox', { name: /Web search/ })
}

describe('AgentToolPicker', () => {
  it('offers web search when the provider hosts it', () => {
    expect(renderPicker(anthropic)).toBeEnabled()
    expect(unavailableReason('web_search', anthropic)).toBeNull()
  })

  it('explains why hosted tools are unavailable and blocks choosing them', () => {
    const checkbox = renderPicker(deepseek)
    expect(checkbox).toBeDisabled()
    expect(screen.getAllByText('Not available with DeepSeek models')).toHaveLength(2)
    expect(screen.getByRole('checkbox', { name: /Code interpreter/ })).toBeDisabled()
  })

  it('still lets an unavailable tool that is already chosen be cleared', () => {
    expect(renderPicker(deepseek, ['web_search'])).toBeEnabled()
  })

  it('offers the code interpreter only where the provider runs it', () => {
    expect(unavailableReason('code_interpreter', anthropic)).toBeNull()
    expect(unavailableReason('code_interpreter', deepseek)).toBe(
      'Not available with DeepSeek models',
    )
  })

  it('treats tools the server runs as always available', () => {
    expect(unavailableReason('http_request', deepseek)).toBeNull()
  })
})
