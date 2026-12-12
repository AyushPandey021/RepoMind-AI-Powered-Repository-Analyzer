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
        <h1 className="text-xl font-semibold text-slate-100">Settings</h1>
        <p className="mt-1 text-sm text-slate-500">
          AI provider configuration. API keys are set through backend environment variables, never in the browser.
        </p>
      </div>
      {providers.isLoading && (
        <div className="flex items-center gap-2 text-sm text-slate-500"><Spinner /> Loading providers...</div>
      )}
      {providers.error && (
        <p className="text-sm text-rose-400">Failed to load provider status. Is the backend running?</p>
      )}
      {providers.data && (
        <div className="grid gap-3 sm:grid-cols-2">
          {Object.entries(providers.data).map(([name, status]) => (
            <Card key={name} className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-medium capitalize text-slate-100">{name}</span>
                <span
                  className={`rounded px-2 py-0.5 text-xs font-medium ${
                    status.configured
                      ? 'bg-emerald-950 text-emerald-400'
                      : 'bg-slate-800 text-slate-500'
                  }`}
                >
                  {status.configured ? 'Configured' : 'Not configured'}
                </span>
              </div>
              <p className="text-xs text-slate-500">{DESCRIPTIONS[name] ?? ''}</p>
              <p className="text-xs text-slate-600">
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
