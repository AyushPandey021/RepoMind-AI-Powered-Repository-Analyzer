import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import { assistantApi, repoApi } from '../api/endpoints'
import type { AssistantAnswer } from '../api/types'
import { Button, Card, ErrorBanner, Input, Spinner } from '../components/ui'

interface Turn {
  question: string
  answer?: AssistantAnswer
  error?: string
}

function formatLatency(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms} ms`
}

const markdownComponents = {
  h1: (props: any) => (
    <h1 className="mt-3 mb-2 text-base font-semibold text-content first:mt-0" {...props} />
  ),
  h2: (props: any) => (
    <h2 className="mt-3 mb-2 text-base font-semibold text-content first:mt-0" {...props} />
  ),
  h3: (props: any) => (
    <h3 className="mt-3 mb-1.5 text-sm font-semibold text-content first:mt-0" {...props} />
  ),
  h4: (props: any) => (
    <h4 className="mt-2 mb-1 text-sm font-semibold text-content first:mt-0" {...props} />
  ),
  p: (props: any) => <p className="my-2 text-sm leading-relaxed text-content first:mt-0 last:mb-0" {...props} />,
  strong: (props: any) => <strong className="font-semibold text-content" {...props} />,
  em: (props: any) => <em className="italic text-content" {...props} />,
  a: (props: any) => <a className="text-sky-600 underline dark:text-sky-400" target="_blank" rel="noreferrer" {...props} />,
  ul: (props: any) => <ul className="my-2 ml-5 list-disc space-y-1 text-sm text-content" {...props} />,
  ol: (props: any) => <ol className="my-2 ml-5 list-decimal space-y-1 text-sm text-content" {...props} />,
  li: (props: any) => <li className="leading-relaxed pl-1" {...props} />,
  blockquote: (props: any) => (
    <blockquote className="my-2 border-l-2 border-surface-border pl-3 text-sm italic text-muted" {...props} />
  ),
  hr: () => <hr className="my-3 border-surface-border" />,
  code: ({ inline, className, children }: any) =>
    inline ? (
      <code className="rounded bg-surface px-1 py-0.5 font-mono text-xs text-sky-700 dark:text-sky-300">
        {children}
      </code>
    ) : (
      <code className={`${className ?? ''} block font-mono text-xs leading-relaxed`}>{children}</code>
    ),
  pre: (props: any) => (
    <pre
      className="my-2 overflow-x-auto rounded-md border border-surface-border bg-surface p-3 text-xs"
      {...props}
    />
  ),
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
  const [editingIndex, setEditingIndex] = useState<number | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)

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
    'What is this repo about?',
    'Which technologies and languages does it use?',
    'Which APIs does it expose?',
    'Where is the main entry point?',
  ]

  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  }, [turns, busy])

  async function ask(e: React.FormEvent) {
    e.preventDefault()
    const q = question.trim()
    if (!q || busy) return
    setQuestion('')
    setEditingIndex(null)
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

  function startEdit(index: number) {
    if (busy) return
    setEditingIndex(index)
    setQuestion(turns[index].question)
    // drop this turn and everything after it; the edited question is re-asked from the input
    setTurns((t) => t.slice(0, index))
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex h-[calc(100vh-19rem)] min-h-[24rem] flex-col gap-4">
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
      <Card className="flex min-h-0 flex-1 flex-col overflow-hidden p-0">
        <div ref={scrollRef} className="flex-1 overflow-y-auto p-5">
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
            <div className="space-y-5">
              {turns.map((turn, i) => (
                <div key={i} className="space-y-1.5">
                  <div className="group flex items-start justify-between gap-2">
                    <p className="whitespace-pre-wrap text-sm font-medium text-content">
                      {turn.question}
                    </p>
                    {!busy && (
                      <button
                        onClick={() => startEdit(i)}
                        title="Edit and re-ask this question"
                        className="shrink-0 rounded px-1.5 py-0.5 text-xs text-faint opacity-0 transition-opacity hover:bg-surface-hover hover:text-content group-hover:opacity-100"
                      >
                        Edit
                      </button>
                    )}
                  </div>
                  {editingIndex === i && (
                    <p className="text-xs text-amber-500">
                      Editing — press Ask to re-submit this question.
                    </p>
                  )}
                  {turn.error && <ErrorBanner message={turn.error} />}
                  {turn.answer && (
                    <div className="rounded-md bg-surface-hover p-3">
                      <div className="max-w-none">
                        <ReactMarkdown components={markdownComponents}>
                          {turn.answer.answer}
                        </ReactMarkdown>
                      </div>
                      <Citations answer={turn.answer} />
                      {turn.answer.uncertainty_note && (
                        <p className="mt-2 text-xs text-amber-500">{turn.answer.uncertainty_note}</p>
                      )}
                      <p className="mt-2 text-xs text-faint">
                        {turn.answer.provider} / {turn.answer.model} &middot; answered in{' '}
                        {formatLatency(turn.answer.latency_ms)}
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
        </div>
      </Card>
      </div>
      <form onSubmit={ask} className="flex gap-2">
        <Input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about this repository..."
          className="flex-1"
        />
        <Button type="submit" disabled={busy || !question.trim()}>
          {editingIndex != null ? 'Re-ask' : 'Ask'}
        </Button>
      </form>
    </div>
  )
}
