import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import { assistantApi, repoApi } from '../api/endpoints'
import type { AssistantAnswer } from '../api/types'
import { Button, Card, ErrorBanner, Input, Spinner } from '../components/ui'

interface Turn {
  question: string
  answer?: AssistantAnswer
  error?: string
}

function Citations({ answer }: { answer: AssistantAnswer }) {
  if (!answer.citations.length) return null
  return (
    <div className="mt-3 border-t border-surface-border pt-2">
      <p className="text-xs font-medium text-muted">Sources</p>
      <ul className="mt-1 space-y-0.5">
        {answer.citations.map((c, i) => (
          <li key={i} className="font-mono text-xs text-sky-600 dark:text-sky-400">
            {c.file_path}
            {c.line != null ? `:${c.line}` : ''}
          </li>
        ))}
      </ul>
      {answer.dropped_citations.length > 0 && (
        <p className="mt-1 text-xs text-amber-500">
          {answer.dropped_citations.length} reference(s) could not be verified against the index and were removed.
        </p>
      )}
    </div>
  )
}

export function AssistantView() {
  const { repoId = '' } = useParams()
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [turns, setTurns] = useState<Turn[]>([])

  const providers = useQuery({
    queryKey: ['assistant-providers'],
    queryFn: assistantApi.providerStatus,
  })
  const repo = useQuery({ queryKey: ['repo', repoId], queryFn: () => repoApi.get(repoId) })

  const providerList = providers.data
    ? (Object.entries(providers.data) as [string, { configured: boolean; cloud: boolean; healthy?: boolean }][])
        .filter(([key]) => !key.startsWith('_'))
    : []
  const anyConfigured = providerList.some(([, p]) => p.configured)
  const cloudOnlyConfigured =
    anyConfigured && providerList.every(([, p]) => !p.configured || p.cloud)
  const cloudGloballyOff = providers.data?._cloud_enabled === false
  const cloudRepoOff = repo.data ? !repo.data.cloud_ai_allowed : false

  const EXAMPLES = [
    'How does authentication work?',
    'Where is the main entry point?',
    'Which files handle API requests?',
    'Summarize the project structure.',
  ]

  async function ask(e: React.FormEvent) {
    e.preventDefault()
    const q = question.trim()
    if (!q || busy) return
    setQuestion('')
    setTurns((t) => [...t, { question: q }])
    setBusy(true)
    try {
      const answer = await assistantApi.ask(repoId, q)
      setTurns((t) => [...t.slice(0, -1), { question: q, answer }])
    } catch (err) {
      setTurns((t) => [
        ...t.slice(0, -1),
        { question: q, error: err instanceof Error ? err.message : 'Request failed' },
      ])
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex h-full flex-col gap-4">
      {providers.isSuccess && !anyConfigured && (
        <div className="rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-800/50 dark:bg-amber-950/40 dark:text-amber-300">
          No AI providers are configured. Install and start Ollama locally, or set an API key
          (e.g. GROQ_API_KEY in backend/.env with CLOUD_AI_ENABLED=true). Static code
          intelligence features remain fully available.
        </div>
      )}
      {providers.isSuccess && cloudOnlyConfigured && cloudGloballyOff && (
        <div className="rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-800/50 dark:bg-amber-950/40 dark:text-amber-300">
          Only cloud AI providers are configured, but CLOUD_AI_ENABLED=false in backend/.env.
          Set it to true and restart the backend to enable cloud answers.
        </div>
      )}
      {providers.isSuccess && cloudOnlyConfigured && !cloudGloballyOff && cloudRepoOff && (
        <div className="rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-800/50 dark:bg-amber-950/40 dark:text-amber-300">
          Only cloud AI providers are configured, but Cloud AI is OFF for this repository.
          Click the &quot;Cloud AI OFF&quot; button in the header to allow cloud answers for it.
        </div>
      )}
      <Card className="flex-1 overflow-y-auto">
        {turns.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-4 text-center">
            <p className="text-sm text-muted">
              Ask a question about this repository — answers are grounded in indexed source code.
            </p>
            <div className="flex max-w-md flex-wrap justify-center gap-2">
              {EXAMPLES.map((ex) => (
                <button
                  key={ex}
                  onClick={() => setQuestion(ex)}
                  className="rounded-full border border-surface-border bg-surface px-3 py-1.5 text-xs text-muted hover:bg-surface-hover hover:text-content"
                >
                  {ex}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            {turns.map((turn, i) => (
              <div key={i} className="space-y-1">
                <p className="text-sm font-medium text-content">{turn.question}</p>
                {turn.error && <ErrorBanner message={turn.error} />}
                {turn.answer && (
                  <div className="rounded-md bg-surface-hover p-3">
                    <p className="whitespace-pre-wrap text-sm text-content">{turn.answer.answer}</p>
                    <Citations answer={turn.answer} />
                    {turn.answer.uncertainty_note && (
                      <p className="mt-2 text-xs text-amber-500">{turn.answer.uncertainty_note}</p>
                    )}
                    <p className="mt-2 text-xs text-faint">
                      {turn.answer.provider} / {turn.answer.model} &middot; {turn.answer.latency_ms} ms
                    </p>
                  </div>
                )}
              </div>
            ))}
            {busy && (
              <div className="flex items-center gap-2 text-sm text-muted">
                <Spinner /> Retrieving context and generating answer...
              </div>
            )}
          </div>
        )}
      </Card>
      <form onSubmit={ask} className="flex gap-2">
        <Input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about this repository..."
          className="flex-1"
        />
        <Button type="submit" disabled={busy || !question.trim()}>Ask</Button>
      </form>
    </div>
  )
}
