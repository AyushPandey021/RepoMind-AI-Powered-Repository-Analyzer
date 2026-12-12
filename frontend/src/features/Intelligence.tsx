import { useQuery } from '@tanstack/react-query'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { intelApi, repoApi } from '../api/endpoints'
import { Card, Chip, ErrorBanner, Input, SkeletonCard, Spinner, StatCard, copyText } from '../components/ui'
import type { FileNode } from '../api/types'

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
  const navigate = useNavigate()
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

  if (stats.isLoading)
    return (
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {Array.from({ length: 5 }).map((_, i) => <SkeletonCard key={i} />)}
      </div>
    )
  if (stats.isError)
    return <p className="text-sm text-muted">Indexing in progress. Stats appear once the repository is ready.</p>

  const s = stats.data!
  const cards = [
    { label: 'Files', value: s.files, to: 'files' },
    { label: 'Symbols', value: s.symbols, to: 'intelligence' },
    { label: 'API endpoints', value: s.endpoints, to: 'intelligence' },
    { label: 'DB models', value: s.models, to: 'intelligence' },
    { label: 'Test files', value: s.test_files, to: 'tests' },
  ]
  const o = overview.data

  return (
    <div className="space-y-6">
      <MetadataCard />
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {cards.map((c) => (
          <StatCard key={c.label} label={c.label} value={c.value} onClick={() => navigate(`/repos/${repoId}/${c.to}`)} />
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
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
        <div className="grid gap-6 lg:grid-cols-2">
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

/* ------------------------------------------------------------------ */
/* File explorer: interactive folder tree                              */
/* ------------------------------------------------------------------ */

interface TreeNode {
  name: string
  path: string
  isDir: boolean
  file?: FileNode
  children: TreeNode[]
}

function buildTree(files: FileNode[]): TreeNode {
  const root: TreeNode = { name: '', path: '', isDir: true, children: [] }
  for (const f of files) {
    const parts = f.path.split('/')
    let node = root
    for (let i = 0; i < parts.length; i++) {
      const isLast = i === parts.length - 1
      const path = parts.slice(0, i + 1).join('/')
      let child = node.children.find((c) => c.name === parts[i] && c.isDir === !isLast)
      if (!child) {
        child = { name: parts[i], path, isDir: !isLast, children: [] }
        node.children.push(child)
      }
      if (isLast) child.file = f
      node = child
    }
  }
  // directories first, then files, alphabetical
  const sortNode = (n: TreeNode) => {
    n.children.sort((a, b) =>
      a.isDir === b.isDir ? a.name.localeCompare(b.name) : a.isDir ? -1 : 1)
    n.children.forEach(sortNode)
  }
  sortNode(root)
  return root
}

const folderIcon = (
  <svg width={13} height={13} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden>
    <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
  </svg>
)
const fileIcon = (
  <svg width={13} height={13} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden>
    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
    <polyline points="14 2 14 8 20 8" />
  </svg>
)

function TreeRow({
  node, depth, selected, onSelect, expanded, toggleDir,
}: {
  node: TreeNode
  depth: number
  selected: string | null
  onSelect: (f: FileNode) => void
  expanded: Set<string>
  toggleDir: (path: string) => void
}) {
  const isOpen = expanded.has(node.path)
  if (node.isDir) {
    return (
      <li>
        <button
          onClick={() => toggleDir(node.path)}
          className="flex w-full items-center gap-1.5 rounded px-2 py-1 text-left text-muted transition-colors hover:bg-surface hover:text-content"
          style={{ paddingLeft: `${depth * 14 + 8}px` }}
        >
          <svg
            width={10} height={10} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.5}
            className={`shrink-0 transition-transform motion-safe:duration-150 ${isOpen ? 'rotate-90' : ''}`}
            aria-hidden
          >
            <polyline points="9 18 15 12 9 6" />
          </svg>
          {folderIcon}
          <span className="truncate">{node.name}</span>
        </button>
        {isOpen && (
          <ul>
            {node.children.map((c) => (
              <TreeRow key={c.path} node={c} depth={depth + 1} selected={selected}
                       onSelect={onSelect} expanded={expanded} toggleDir={toggleDir} />
            ))}
          </ul>
        )}
      </li>
    )
  }
  const f = node.file!
  const isSelected = selected === f.id
  return (
    <li>
      <button
        onClick={() => onSelect(f)}
        title={f.path}
        className={`flex w-full items-center gap-1.5 rounded px-2 py-1 text-left transition-colors ${
          isSelected ? 'bg-accent/15 text-accent' : 'text-muted hover:bg-surface hover:text-content'
        }`}
        style={{ paddingLeft: `${depth * 14 + 24}px` }}
      >
        {fileIcon}
        <span className="truncate">{node.name}</span>
        {f.is_test && (
          <span className="ml-auto shrink-0 rounded bg-purple-500/10 px-1 text-[9px] font-semibold text-purple-600 dark:text-purple-300">
            T
          </span>
        )}
      </button>
    </li>
  )
}

export function FileExplorer() {
  const { repoId } = useParams<{ repoId: string }>()
  const [searchParams, setSearchParams] = useSearchParams()
  const selected = searchParams.get('file') // file id == path in this API
  const [filter, setFilter] = useState('')
  const [lang, setLang] = useState('')
  const [expanded, setExpanded] = useState<Set<string>>(new Set())

  const tree = useQuery({ queryKey: ['tree', repoId], queryFn: () => repoApi.tree(repoId!) })
  const file = useQuery({
    queryKey: ['file', repoId, selected],
    queryFn: () => repoApi.file(repoId!, selected!),
    enabled: !!selected,
  })

  const files = useMemo(() => {
    const all = tree.data ?? []
    const f = filter.trim().toLowerCase()
    return all.filter((x) =>
      (!f || x.path.toLowerCase().includes(f)) &&
      (!lang || x.language === lang))
  }, [tree.data, filter, lang])

  // when a filter is active, show a flat list; otherwise the folder tree
  const filtering = filter.trim() !== '' || lang !== ''
  const rootNode = useMemo(() => buildTree(files), [files])
  const languages = useMemo(
    () => [...new Set((tree.data ?? []).map((f) => f.language).filter(Boolean))].sort(),
    [tree.data],
  )

  // auto-expand ancestors of the selected file
  useEffect(() => {
    if (!selected || !tree.data) return
    const parts = selected.split('/')
    setExpanded((prev) => {
      const next = new Set(prev)
      for (let i = 1; i < parts.length; i++) next.add(parts.slice(0, i).join('/'))
      return next
    })
  }, [selected, tree.data])

  function toggleDir(path: string) {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(path)) next.delete(path)
      else next.add(path)
      return next
    })
  }

  function select(f: FileNode) {
    setSearchParams(f.id === selected ? {} : { file: f.id }, { replace: false })
  }

  if (tree.isLoading) return <Spinner label="Loading file tree..." />
  if (tree.isError) return <ErrorBanner message="Could not load the file tree." />

  const crumbs = selected ? selected.split('/') : []

  return (
    <div className="grid gap-4 lg:grid-cols-[340px_1fr]">
      {/* ---------- tree / filter list ---------- */}
      <div className="rounded-lg border border-surface-border bg-surface-raised">
        <div className="space-y-2 border-b border-surface-border p-3">
          <Input placeholder="Filter paths..." value={filter} onChange={(e) => setFilter(e.target.value)} />
          <select
            value={lang}
            onChange={(e) => setLang(e.target.value)}
            className="w-full rounded-md border border-surface-border bg-surface px-2 py-1.5 text-xs text-content"
          >
            <option value="">All languages</option>
            {languages.map((l) => <option key={l} value={l}>{l}</option>)}
          </select>
        </div>
        <ul className="max-h-[65vh] overflow-y-auto p-1 font-mono text-xs">
          {files.length === 0 && (
            <li className="px-2 py-6 text-center text-muted">No files match.</li>
          )}
          {filtering
            ? files.slice(0, 400).map((f) => (
                <li key={f.id}>
                  <button
                    onClick={() => select(f)}
                    title={f.path}
                    className={`w-full truncate rounded px-2 py-1.5 text-left transition-colors ${
                      selected === f.id ? 'bg-accent/15 text-accent' : 'text-muted hover:bg-surface hover:text-content'
                    }`}
                  >
                    {f.path}
                  </button>
                </li>
              ))
            : rootNode.children.map((c) => (
                <TreeRow key={c.path} node={c} depth={0} selected={selected}
                         onSelect={select} expanded={expanded} toggleDir={toggleDir} />
              ))}
          {filtering && files.length > 400 && (
            <li className="px-2 py-2 text-center text-[11px] text-faint">
              Showing the first 400 of {files.length} matches — refine the filter to narrow down.
            </li>
          )}
        </ul>
      </div>

      {/* ---------- preview ---------- */}
      <div className="min-w-0 rounded-lg border border-surface-border bg-surface-raised">
        {!selected && (
          <div className="p-8 text-sm text-muted">
            Select a file from the tree to view its source.
          </div>
        )}
        {selected && file.isLoading && <div className="p-4"><Spinner /></div>}
        {selected && file.isError && <div className="p-4"><ErrorBanner message={String(file.error)} /></div>}
        {file.data && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-surface-border px-4 py-2">
              {/* breadcrumb */}
              <div className="flex min-w-0 flex-wrap items-center gap-1 font-mono text-xs text-muted">
                {crumbs.map((c, i) => (
                  <span key={i} className="flex items-center gap-1">
                    {i > 0 && <span className="text-content-faint">/</span>}
                    <span className={i === crumbs.length - 1 ? 'text-content' : ''}>{c}</span>
                  </span>
                ))}
              </div>
              <div className="flex shrink-0 items-center gap-2 text-xs text-muted">
                <Chip>{file.data.language || 'text'}</Chip>
                {file.data.size_bytes > 0 && <span>{formatBytes(file.data.size_bytes)}</span>}
                <button
                  onClick={() => void copyText(file.data!.path, 'File path copied')}
                  className="rounded px-1.5 py-0.5 text-faint transition-colors hover:bg-surface hover:text-content"
                  title="Copy file path"
                >
                  Copy path
                </button>
              </div>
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
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState<string | undefined>()
  const symbols = useQuery({
    queryKey: ['symbols', repoId, kind, query],
    queryFn: () => intelApi.symbols(repoId!, { kind, q: query || undefined }),
    retry: false,
  })
  const endpoints = useQuery({ queryKey: ['endpoints', repoId], queryFn: () => intelApi.endpoints(repoId!), retry: false })
  const models = useQuery({ queryKey: ['models', repoId], queryFn: () => intelApi.models(repoId!), retry: false })

  const openFile = (path: string) =>
    navigate(`/repos/${repoId}/files?file=${encodeURIComponent(path)}`)

  if (symbols.isError)
    return <p className="text-sm text-muted">Code intelligence becomes available after indexing completes.</p>

  const METHOD_TONES: Record<string, 'success' | 'accent' | 'warning' | 'danger' | 'purple'> = {
    GET: 'success', POST: 'accent', PUT: 'warning', PATCH: 'warning', DELETE: 'danger',
  }

  return (
    <div className="space-y-6">
      <Card>
        <div className="mb-4 flex flex-col gap-2 sm:flex-row">
          <Input placeholder="Search symbols..." value={query} onChange={(e) => setQuery(e.target.value)} />
          <select
            value={kind ?? ''}
            onChange={(e) => setKind(e.target.value || undefined)}
            className="rounded-md border border-surface-border bg-surface px-3 py-2 text-sm text-content sm:w-44"
          >
            <option value="">All kinds</option>
            <option value="function">Functions</option>
            <option value="method">Methods</option>
            <option value="class">Classes</option>
            <option value="component">Components</option>
          </select>
        </div>
        {symbols.isLoading && <Spinner />}
        <ul className="max-h-72 space-y-0.5 overflow-y-auto font-mono text-xs">
          {(symbols.data ?? []).map((s) => (
            <li key={s.id}>
              <button
                onClick={() => openFile(s.file_path)}
                title={`Open ${s.file_path}:${s.line_start}`}
                className="flex w-full items-baseline justify-between gap-3 rounded px-2 py-1 text-left transition-colors hover:bg-surface"
              >
                <span className="min-w-0 truncate">
                  <span className={KIND_STYLES[s.kind] ?? 'text-content'}>{s.name}</span>
                  <span className="ml-2 text-faint">{s.signature}</span>
                </span>
                <span className="shrink-0 text-muted">
                  {s.file_path}:{s.line_start}
                </span>
              </button>
            </li>
          ))}
          {symbols.data && symbols.data.length === 0 && (
            <li className="px-2 py-4 text-center text-muted">No symbols match.</li>
          )}
        </ul>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-content">API endpoints</h3>
          <ul className="max-h-64 space-y-0.5 overflow-y-auto font-mono text-xs">
            {(endpoints.data ?? []).map((e) => (
              <li key={e.id}>
                <button
                  onClick={() => openFile(e.file_path)}
                  title={`Open ${e.file_path}:${e.line_start}`}
                  className="flex w-full justify-between gap-3 rounded px-2 py-1 text-left transition-colors hover:bg-surface"
                >
                  <span className="min-w-0 truncate">
                    <Chip tone={METHOD_TONES[e.method.toUpperCase()] ?? 'neutral'} className="mr-2 font-mono">{e.method}</Chip>
                    <span className="text-content">{e.path}</span>
                  </span>
                  <span className="shrink-0 text-muted">{e.file_path}:{e.line_start}</span>
                </button>
              </li>
            ))}
            {(endpoints.data ?? []).length === 0 && <li className="px-2 py-1 text-muted">None detected</li>}
          </ul>
        </Card>
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-content">Database models</h3>
          <ul className="max-h-64 space-y-2 overflow-y-auto text-xs">
            {(models.data ?? []).map((m) => (
              <li key={m.id}>
                <button
                  onClick={() => openFile(m.file_path)}
                  title={`Open ${m.file_path}:${m.line_start}`}
                  className="w-full rounded border border-surface-border p-2 text-left transition-colors hover:border-accent/50"
                >
                  <div className="flex justify-between gap-2">
                    <span className="font-semibold text-rose-600 dark:text-rose-300">{m.name}</span>
                    <span className="shrink-0 text-muted">{m.file_path}:{m.line_start}</span>
                  </div>
                  <p className="mt-1 truncate font-mono text-muted" title={m.columns.slice(0, 8).map((c) => `${c.name}: ${c.type}`).join(', ')}>
                    {m.columns.slice(0, 6).map((c) => c.name).join(', ') || m.table_name}
                  </p>
                </button>
              </li>
            ))}
            {(models.data ?? []).length === 0 && <li className="text-muted">None detected</li>}
          </ul>
        </Card>
      </div>
    </div>
  )
}
