import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import { intelApi, repoApi } from '../api/endpoints'
import { Button, Card, ErrorBanner, Spinner } from '../components/ui'

export function TestsView() {
  const { repoId = '' } = useParams()
  const [selected, setSelected] = useState('')

  const tests = useQuery({
    queryKey: ['tests', repoId],
    queryFn: () => intelApi.tests(repoId),
    retry: false,
  })
  const tree = useQuery({ queryKey: ['tree', repoId], queryFn: () => repoApi.tree(repoId), retry: false })
  const meta = useQuery({
    queryKey: ['repo-metadata', repoId],
    queryFn: () => intelApi.metadata(repoId),
    retry: false,
  })
  const [requested, setRequested] = useState('')
  const recommendation = useQuery({
    queryKey: ['test-rec', repoId, requested],
    queryFn: () => intelApi.testRecommendations(repoId, requested),
    enabled: !!requested,
    retry: false,
  })

  if (tests.isLoading) return <Spinner label="Analyzing test coverage..." />
  if (tests.isError)
    return <p className="text-sm text-muted">Test intelligence becomes available after indexing completes.</p>

  const sourceFiles = (tree.data ?? []).filter((f) => !f.is_test)
  const rec = recommendation.data

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
        <span>Detection is static — tests shown here are found in the repository, not executed by RepoMind.</span>
        {meta.data && meta.data.test_frameworks.length > 0 && (
          <span className="flex flex-wrap items-center gap-1.5">
            <span className="text-faint">Detected frameworks:</span>
            {meta.data.test_frameworks.map((tf) => (
              <span key={tf} className="rounded bg-purple-500/10 px-1.5 py-0.5 text-[10px] font-medium text-purple-600 dark:text-purple-300">
                {tf}
              </span>
            ))}
          </span>
        )}
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-content">
            Test files ({tests.data!.total})
          </h3>
          {tests.data!.test_files.length === 0 ? (
            <p className="text-xs text-muted">No test files were detected in this repository.</p>
          ) : (
            <ul className="max-h-72 space-y-3 overflow-y-auto">
              {tests.data!.test_files.map((t) => (
                <li key={t.path}>
                  <p className="font-mono text-xs text-sky-600 dark:text-sky-300">{t.path}</p>
                  {t.exercises.length > 0 ? (
                    <p className="ml-3 text-xs text-muted">
                      exercises {t.exercises.length} source file(s):{' '}
                      <span className="font-mono">{t.exercises.slice(0, 5).join(', ')}</span>
                      {t.exercises.length > 5 && ' ...'}
                    </p>
                  ) : (
                    <p className="ml-3 text-xs text-amber-500">no statically traceable source files</p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card>
          <h3 className="mb-1 text-sm font-semibold text-content">
            Coverage gaps ({tests.data!.coverage_gaps.length})
          </h3>
          <p className="mb-3 text-xs text-muted">
            Source files that no test reaches (static import analysis only). Sorted by how many
            modules depend on them.
          </p>
          {tests.data!.coverage_gaps.length === 0 ? (
            <p className="text-xs text-emerald-600 dark:text-emerald-400">Every indexed source file is reached by at least one test.</p>
          ) : (
            <ul className="max-h-72 space-y-1 overflow-y-auto font-mono text-xs">
              {tests.data!.coverage_gaps.map((g) => (
                <li key={g.path} className="flex items-center justify-between gap-2">
                  <span className="truncate text-content">{g.path}</span>
                  <span className="shrink-0 text-faint">{g.dependents} dependents</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card>
        <h3 className="mb-1 text-sm font-semibold text-content">Test scenario recommendations</h3>
        <p className="mb-4 text-xs text-muted">
          AI-suggested scenarios for a source file, grounded in its code and existing test
          conventions. Generated tests must be reviewed and executed before being trusted.
        </p>
        <div className="flex gap-2">
          <select
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
            className="flex-1 rounded-md border border-surface-border bg-surface px-3 py-2 text-sm text-content"
          >
            <option value="">Select a source file...</option>
            {sourceFiles.map((f) => (
              <option key={f.id} value={f.path}>{f.path}</option>
            ))}
          </select>
          <Button disabled={!selected} onClick={() => setRequested(selected)}>
            Recommend tests
          </Button>
        </div>
      </Card>

      {requested && recommendation.isLoading && (
        <div className="flex items-center gap-2 text-sm text-muted">
          <Spinner /> Retrieving evidence and generating scenarios...
        </div>
      )}
      {requested && recommendation.isError && (
        <ErrorBanner message="Could not generate recommendations." />
      )}
      {rec && (
        <Card>
          <div className="mb-2 flex items-center justify-between">
            <h4 className="font-mono text-xs text-sky-600 dark:text-sky-300">{rec.file_path}</h4>
            <span className="rounded bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-medium text-amber-600 dark:text-amber-400">
              AI suggestion — not executed
            </span>
          </div>
          <div className="mb-2 text-right text-xs text-faint">
            {rec.provider ? `${rec.provider} / ${rec.model} · ${rec.latency_ms} ms` : ''}
          </div>
          {rec.uncertainty_note && (
            <p className="mb-2 text-xs text-amber-500">{rec.uncertainty_note}</p>
          )}
          {rec.recommendation ? (
            <p className="whitespace-pre-wrap text-sm text-content">{rec.recommendation}</p>
          ) : (
            !rec.uncertainty_note && <p className="text-xs text-muted">No scenarios generated.</p>
          )}
        </Card>
      )}
    </div>
  )
}
