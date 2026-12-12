import { useQuery } from '@tanstack/react-query'
import { assistantApi } from '../api/endpoints'
import { Card, Spinner } from '../components/ui'

const DESCRIPTIONS: Record<string, string> = {
  ollama: 'Local models via Ollama. Code never leaves this machine.',
  gemini: 'Google Gemini. Cloud provider — requires API key and cloud AI enabled.',
  openai: 'OpenAI models. Cloud provider — requires API key and cloud AI enabled.',
  groq: 'Groq low-latency inference. Cloud provider — requires API key and cloud AI enabled.',
  mistral: 'Mistral AI models. Cloud provider — requires API key and cloud AI enabled.',
}

export function SettingsPage() {
  const providers = useQuery({
    queryKey: ['assistant-providers'],
    queryFn: assistantApi.providerStatus,
  })

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-content">Settings</h1>
        <p className="mt-1 text-sm text-muted">
          AI provider configuration. API keys are set through backend environment variables, never in the browser.
        </p>
      </div>
      {providers.isLoading && (
        <div className="flex items-center gap-2 text-sm text-muted"><Spinner /> Loading providers...</div>
      )}
      {providers.error && (
        <p className="text-sm text-rose-400">Failed to load provider status. Is the backend running?</p>
      )}
      {providers.data && (
        <div className="grid gap-3 sm:grid-cols-2">
          {Object.entries(providers.data)
            .filter((pair): pair is [string, { configured: boolean; cloud: boolean; healthy?: boolean }] =>
              !pair[0].startsWith('_'))
            .map(([name, status]) => (
            <Card key={name} className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-medium capitalize text-content">{name}</span>
                <span
                  className={`rounded px-2 py-0.5 text-xs font-medium ${
                    status.configured
                      ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-400'
                      : 'bg-surface-border text-muted'
                  }`}
                >
                  {status.configured ? 'Configured' : 'Not configured'}
                </span>
              </div>
              <p className="text-xs text-muted">{DESCRIPTIONS[name] ?? ''}</p>
              <p className="text-xs text-faint">
                {status.cloud ? 'Cloud processing' : 'Local processing'}
                {status.healthy != null && (status.healthy ? ' · Healthy' : ' · Unreachable')}
              </p>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
