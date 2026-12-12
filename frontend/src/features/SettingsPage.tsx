import { useQuery } from '@tanstack/react-query'
import { assistantApi } from '../api/endpoints'
import { Card, Chip, Spinner } from '../components/ui'

const DESCRIPTIONS: Record<string, string> = {
  ollama: 'Local models via Ollama. Code never leaves this machine.',
  gemini: 'Google Gemini. Cloud provider — requires API key and cloud AI enabled.',
  openai: 'OpenAI models. Cloud provider — requires API key and cloud AI enabled.',
  groq: 'Groq low-latency inference. Cloud provider — requires API key and cloud AI enabled.',
  mistral: 'Mistral AI models. Cloud provider — requires API key and cloud AI enabled.',
}

interface ProviderInfo {
  configured: boolean
  cloud: boolean
  healthy?: boolean
}

function StatusDot({ state }: { state: 'ok' | 'down' | 'unknown' }) {
  const color =
    state === 'ok'
      ? 'bg-emerald-500'
      : state === 'down'
        ? 'bg-red-500'
        : 'bg-content-faint'
  return <span className={`inline-block h-2 w-2 shrink-0 rounded-full ${color}`} aria-hidden />
}

export function SettingsPage() {
  const providers = useQuery({
    queryKey: ['assistant-providers'],
    queryFn: assistantApi.providerStatus,
    refetchInterval: 60_000,
  })

  const entries = providers.data
    ? (Object.entries(providers.data) as [string, ProviderInfo][])
        .filter(([key]) => !key.startsWith('_'))
        .sort(([a], [b]) => a.localeCompare(b))
    : []
  const cloudEnabled = providers.data?._cloud_enabled !== false

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-content">AI Providers</h1>
          <p className="mt-1 text-sm text-muted">
            API keys are set through backend environment variables — never in the browser. The
            assistant picks the configured provider automatically; factual questions never need one.
          </p>
        </div>
        <button
          onClick={() => void providers.refetch()}
          disabled={providers.isFetching}
          className="rounded-md border border-surface-border px-3 py-1.5 text-xs text-muted transition-colors hover:bg-surface hover:text-content disabled:opacity-50"
        >
          {providers.isFetching ? 'Checking...' : 'Test connection'}
        </button>
      </div>

      {!cloudEnabled && (
        <p className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-700 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
          Cloud providers are globally disabled (CLOUD_AI_ENABLED=false in backend/.env). Only
          local providers such as Ollama will answer.
        </p>
      )}

      {providers.isLoading && (
        <div className="flex items-center gap-2 text-sm text-muted"><Spinner /> Loading providers...</div>
      )}
      {providers.error && (
        <p className="text-sm text-red-600 dark:text-red-400">Failed to load provider status. Is the backend running?</p>
      )}

      {providers.data && (
        <div className="grid gap-3 sm:grid-cols-2">
          {entries.map(([name, status]) => {
            const dot: 'ok' | 'down' | 'unknown' =
              status.configured && status.healthy == null
                ? 'ok'
                : status.healthy === true
                  ? 'ok'
                  : status.healthy === false
                    ? 'down'
                    : 'unknown'
            return (
              <Card key={name} className="space-y-2 transition-colors hover:border-accent/40">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 font-medium capitalize text-content">
                    <StatusDot state={dot} />
                    {name}
                  </span>
                  <span
                    className={`rounded px-2 py-0.5 text-xs font-medium ${
                      status.configured
                        ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-400'
                        : 'bg-surface-border text-muted'
                    }`}
                  >
                    {status.configured ? 'Configured' : 'Not configured'}
                  </span>
                </div>
                <p className="text-xs text-muted">{DESCRIPTIONS[name] ?? ''}</p>
                <div className="flex flex-wrap gap-1.5">
                  <Chip tone={status.cloud ? 'purple' : 'success'}>
                    {status.cloud ? 'Cloud processing' : 'Local processing'}
                  </Chip>
                  {status.cloud && !cloudEnabled && <Chip tone="warning">Cloud disabled globally</Chip>}
                  {status.healthy != null &&
                    (status.healthy ? (
                      <Chip tone="success">Reachable</Chip>
                    ) : (
                      <Chip tone="danger">Unreachable</Chip>
                    ))}
                </div>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
