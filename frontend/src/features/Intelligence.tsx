import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { useParams } from 'react-router-dom'
import { intelApi, repoApi } from '../api/endpoints'
import { Card, ErrorBanner, Input, Spinner } from '../components/ui'

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

function formatDate(iso: string | null): string {
  if (!iso) return 'Not recorded'
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? 'Not recorded' : d.toLocaleDateString()
}

function MetadataCard() {
  const { repoId } = useParams<{ repoId: string }>()
  const meta = useQuery({
    queryKey: ['repo-metadata', repoId],
    queryFn: () => intelApi.metadata(repoId!),
    retry: false,
  })
  if (meta.isLoading) return <Card><Spinner label="Loading metadata..." /></Card>
  if (meta.isError || !meta.data) return null
  const { identity, dates } = meta.data
  const rows: [string, ReactNode][] = [
    ['Owner', <span className="font-medium text-content">{identity.owner}</span>],
    ['Created', formatDate(dates.created_at)],
    ['Last push', formatDate(dates.pushed_at)],
    ['Default branch', <span className="font-mono text-xs">{identity.default_branch}</span>],
    ['License', identity.license || 'Not reported'],
    ['Stars', identity.stars.toLocaleString()],
    ['Open issues', identity.open_issues.toLocaleString()],
    ['Indexed', formatDate(dates.indexed_at)],
  ]
  return (
    <Card>
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-content">Repository facts</h3>
        <span className="rounded bg-emerald-500/10 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-emerald-600 dark:text-emerald-400">
          Verified from GitHub API
        </span>
      </div>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-xs sm:grid-cols-4">
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt className="text-faint">{label}</dt>
            <dd className="mt-0.5 text-muted">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 border-t border-surface-border pt-2 text-[11px] text-faint">
        The owner is the current GitHub owner — the original creator is not verified.
      </p>
    </Card>
  )
}

function DependenciesCard() {
  const { repoId } = useParams<{ repoId: string }>()
  const meta = useQuery({
    queryKey: ['repo-metadata', repoId],
    queryFn: () => intelApi.metadata(repoId!),
    retry: false,
  })
  if (meta.isError || !meta.data) return null
  const deps = meta.data.dependencies
  const manifests = Object.keys(deps)
  if (manifests.length === 0) return null
  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-semibold text-content">Declared dependencies</h3>
        {meta.data.test_frameworks.map((tf) => (
          <span key={tf} className="rounded bg-purple-500/10 px-1.5 py-0.5 text-[10px] font-medium text-purple-600 dark:text-purple-300">
            {tf}
          </span>
        ))}
      </div>
      <div className="space-y-3">
        {manifests.map((manifest) => {
          const entries = Object.entries(deps[manifest])
          return (
            <div key={manifest}>
              <p className="mb-1 font-mono text-[11px] text-faint">{manifest}</p>
              <div className="flex max-h-40 flex-wrap gap-1.5 overflow-y-auto">
                {entries.map(([name, version]) => (
                  <span key={name} className="rounded border border-surface-border bg-surface px-1.5 py-0.5 font-mono text-[11px] text-muted">
                    {name}{version ? <span className="text-faint">@{version}</span> : null}
                  </span>
                ))}
              </div>
            </div>
          )
        })}
      </div>
    </Card>
  )
}

export function Overview() {
  const { repoId } = useParams<{ repoId: string }>()
  const repo = useQuery({ queryKey: ['repo', repoId], queryFn: () => repoApi.get(repoId!) })
  const stats = useQuery({
    queryKey: ['repo-stats', repoId],
    queryFn: () => intelApi.stats(repoId!),
    retry: false,
  })
  const overview = useQuery({
    queryKey: ['repo-overview', repoId],
    queryFn: () => intelApi.overview(repoId!),
    retry: false,
  })

  if (stats.isLoading) return <Spinner label="Loading stats..." />
  if (stats.isError)
    return <p className="text-sm text-muted">Indexing in progress. Stats appear once the repository is ready.</p>

  const s = stats.data!
  const cards = [
    { label: 'Files', value: s.files },
    { label: 'Symbols', value: s.symbols },
    { label: 'API endpoints', value: s.endpoints },
    { label: 'DB models', value: s.models },
    { label: 'Test files', value: s.test_files },
  ]
  const o = overview.data

  return (
    <div className="space-y-6">
      <MetadataCard />
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {cards.map((c) => (
          <Card key={c.label} className="text-center">
            <p className="text-2xl font-bold text-content">{c.value}</p>
            <p className="mt-1 text-xs text-muted">{c.label}</p>
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-6">
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-content">Languages</h3>
          {Object.entries(repo.data?.languages ?? {}).map(([lang, pct]) => (
            <div key={lang} className="mb-2">
              <div className="mb-1 flex justify-between text-xs text-muted">
                <span>{lang}</span><span>{pct}%</span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-surface-border">
                <div className="h-full bg-accent" style={{ width: `${pct}%` }} />
              </div>
            </div>
          ))}
          {o && (o.code_files > 0 || o.doc_files > 0) && (
            <p className="mt-3 border-t border-surface-border pt-2 text-xs text-muted">
              {o.code_files} code file{o.code_files === 1 ? '' : 's'} &middot; {o.doc_files} doc file{o.doc_files === 1 ? '' : 's'}
            </p>
          )}
        </Card>
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-content">Frameworks &amp; technologies</h3>
          <div className="flex flex-wrap gap-2">
            {(repo.data?.frameworks ?? []).map((f) => (
              <span key={f} className="rounded bg-surface-border px-2 py-1 text-xs text-content">{f}</span>
            ))}
            {(repo.data?.frameworks ?? []).length === 0 && (
              <p className="text-xs text-muted">None detected</p>
            )}
          </div>
          {s.layers && Object.keys(s.layers).length > 0 && (
            <>
              <h3 className="mb-2 mt-4 text-sm font-semibold text-content">Layers</h3>
              <div className="flex flex-wrap gap-2">
                {Object.entries(s.layers).map(([layer, count]) => (
                  <span key={layer} className="rounded bg-surface-border px-2 py-1 text-xs text-content">
                    {layer}: {count}
                  </span>
                ))}
              </div>
            </>
          )}
        </Card>
      </div>

      {o && (
        <div className="grid grid-cols-2 gap-6">
          <Card>
            <h3 className="mb-3 text-sm font-semibold text-content">
              Directory breakdown <span className="ml-1 text-xs font-normal text-muted">top-level</span>
            </h3>            {o.directories.length === 0 ? (
              <p className="text-xs text-muted">No files indexed.</p>
            ) : (
              <ul className="space-y-1.5">
                {o.directories.map((d) => (
                  <li key={d.dir} className="flex items-center justify-between gap-3 text-xs">
                    <span className="truncate font-mono text-content" title={d.dir}>{d.dir}</span>
                    <span className="flex shrink-0 items-center gap-2">
                      {d.languages.map(([lang]) => (
                        <span key={lang} className="rounded bg-surface-border px-1.5 py-0.5 text-[10px] text-muted">{lang}</span>
                      ))}
                      <span className="text-muted">{d.files} file{d.files === 1 ? '' : 's'}</span>
                      <span className="text-faint">{formatBytes(d.bytes)}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card>
            <h3 className="mb-3 text-sm font-semibold text-content">Largest files</h3>
            {o.largest_files.length === 0 ? (
              <p className="text-xs text-muted">No files indexed.</p>
            ) : (
              <ul className="space-y-1.5">
                {o.largest_files.map((f) => (
                  <li key={f.path} className="flex items-center justify-between gap-3 text-xs">
                    <span className="truncate font-mono text-content" title={f.path}>{f.path}</span>
                    <span className="shrink-0 text-muted">{formatBytes(f.size_bytes)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}

      <DependenciesCard />

      {o?.readme && (
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-content">
            README <span className="ml-1 font-mono text-xs font-normal text-muted">{o.readme.path}</span>
          </h3>
          <pre className="max-h-96 overflow-y-auto whitespace-pre-wrap font-mono text-xs leading-5 text-muted">
            {o.readme.excerpt}
          </pre>
        </Card>
      )}
    </div>
  )
}

export function FileExplorer() {
  const { repoId } = useParams<{ repoId: string }>()
  const [selected, setSelected] = useState<string | null>(null)
  const [filter, setFilter] = useState('')
  const tree = useQuery({ queryKey: ['tree', repoId], queryFn: () => repoApi.tree(repoId!) })
  const file = useQuery({
    queryKey: ['file', repoId, selected],
    queryFn: () => repoApi.file(repoId!, selected!),
    enabled: !!selected,
  })

  if (tree.isLoading) return <Spinner label="Loading file tree..." />
  const files = (tree.data ?? []).filter((f) => f.path.includes(filter))

  return (
    <div className="grid grid-cols-[320px_1fr] gap-4">
      <div className="rounded-lg border border-surface-border bg-surface-raised">
        <div className="border-b border-surface-border p-3">
          <Input placeholder="Filter paths..." value={filter} onChange={(e) => setFilter(e.target.value)} />
        </div>
        <ul className="max-h-[65vh] overflow-y-auto p-1 font-mono text-xs">
          {files.map((f) => (
            <li key={f.id}>
              <button
                onClick={() => setSelected(f.id)}
                className={`w-full truncate rounded px-2 py-1.5 text-left ${
                  selected === f.id ? 'bg-accent/20 text-accent' : 'text-muted hover:bg-surface hover:text-content'
                }`}
                title={f.path}
              >
                {f.is_test ? '[T] ' : ''}{f.path}
              </button>
            </li>
          ))}
        </ul>
      </div>
      <div className="rounded-lg border border-surface-border bg-surface-raised">
        {!selected && <p className="p-8 text-sm text-muted">Select a file to view its source.</p>}
        {selected && file.isLoading && <div className="p-4"><Spinner /></div>}
        {selected && file.isError && <div className="p-4"><ErrorBanner message={String(file.error)} /></div>}
        {file.data && (
          <>
            <div className="border-b border-surface-border px-4 py-2 font-mono text-xs text-muted">
              {file.data.path} ({file.data.language || 'text'})
            </div>
            <pre className="max-h-[65vh] overflow-auto p-4 font-mono text-xs leading-5 text-content">
              {file.data.content.split('\n').map((line, i) => (
                <div key={i} className="flex">
                  <span className="w-10 shrink-0 select-none pr-3 text-right text-faint">{i + 1}</span>
                  <span className="whitespace-pre-wrap">{line}</span>
                </div>
              ))}
            </pre>
          </>
        )}
      </div>
    </div>
  )
}

const KIND_STYLES: Record<string, string> = {
  function: 'text-sky-600 dark:text-sky-300', method: 'text-emerald-600 dark:text-emerald-300', class: 'text-amber-600 dark:text-amber-300',
  component: 'text-purple-600 dark:text-purple-300', model: 'text-rose-600 dark:text-rose-300',
}

export function CodeIntelligence() {
  const { repoId } = useParams<{ repoId: string }>()
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState<string | undefined>()
  const symbols = useQuery({
    queryKey: ['symbols', repoId, kind, query],
    queryFn: () => intelApi.symbols(repoId!, { kind, q: query || undefined }),
    retry: false,
  })
  const endpoints = useQuery({ queryKey: ['endpoints', repoId], queryFn: () => intelApi.endpoints(repoId!), retry: false })
  const models = useQuery({ queryKey: ['models', repoId], queryFn: () => intelApi.models(repoId!), retry: false })

  if (symbols.isError)
    return <p className="text-sm text-muted">Code intelligence becomes available after indexing completes.</p>

  return (
    <div className="space-y-6">
      <Card>
        <div className="mb-4 flex gap-2">
          <Input placeholder="Search symbols..." value={query} onChange={(e) => setQuery(e.target.value)} />
          <select
            value={kind ?? ''}
            onChange={(e) => setKind(e.target.value || undefined)}
            className="rounded-md border border-surface-border bg-surface px-3 text-sm text-content"
          >
            <option value="">All kinds</option>
            <option value="function">Functions</option>
            <option value="method">Methods</option>
            <option value="class">Classes</option>
            <option value="component">Components</option>
          </select>
        </div>
        {symbols.isLoading && <Spinner />}
        <ul className="max-h-72 space-y-1 overflow-y-auto font-mono text-xs">
          {(symbols.data ?? []).map((s) => (
            <li key={s.id} className="flex items-baseline justify-between rounded px-2 py-1 hover:bg-surface">
              <span>
                <span className={KIND_STYLES[s.kind] ?? 'text-content'}>{s.name}</span>
                <span className="ml-2 text-faint">{s.signature}</span>
              </span>
              <span className="ml-4 shrink-0 text-muted">
                {s.file_path}:{s.line_start}
              </span>
            </li>
          ))}
          {symbols.data && symbols.data.length === 0 && (
            <li className="px-2 py-4 text-center text-muted">No symbols match.</li>
          )}
        </ul>
      </Card>

      <div className="grid grid-cols-2 gap-6">
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-content">API endpoints</h3>
          <ul className="max-h-64 space-y-1 overflow-y-auto font-mono text-xs">
            {(endpoints.data ?? []).map((e) => (
              <li key={e.id} className="flex justify-between rounded px-2 py-1 hover:bg-surface">
                <span>
                  <span className="mr-2 rounded bg-surface-border px-1.5 py-0.5 text-[10px] text-emerald-600 dark:text-emerald-300">{e.method}</span>
                  <span className="text-content">{e.path}</span>
                </span>
                <span className="text-muted">{e.file_path}:{e.line_start}</span>
              </li>
            ))}
            {(endpoints.data ?? []).length === 0 && <li className="text-muted">None detected</li>}
          </ul>
        </Card>
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-content">Database models</h3>
          <ul className="max-h-64 space-y-2 overflow-y-auto text-xs">
            {(models.data ?? []).map((m) => (
              <li key={m.id} className="rounded border border-surface-border p-2">
                <div className="flex justify-between">
                  <span className="font-semibold text-rose-600 dark:text-rose-300">{m.name}</span>
                  <span className="text-muted">{m.file_path}:{m.line_start}</span>
                </div>
                <p className="mt-1 font-mono text-muted">
                  {m.columns.slice(0, 6).map((c) => c.name).join(', ') || m.table_name}
                </p>
              </li>
            ))}
            {(models.data ?? []).length === 0 && <li className="text-muted">None detected</li>}
          </ul>
        </Card>
      </div>
    </div>
  )
}
