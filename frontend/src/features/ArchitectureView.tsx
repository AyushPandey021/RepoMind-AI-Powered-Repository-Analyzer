import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import ReactFlow, { Background, Controls, type Edge, type Node } from 'reactflow'
import 'reactflow/dist/style.css'
import { intelApi, repoApi } from '../api/endpoints'
import { Card, Chip, ErrorBanner, Spinner } from '../components/ui'
import { useThemeStore } from '../stores/themeStore'

const LAYER_COLORS: Record<string, string> = {
  frontend: '#8b5cf6',
  backend: '#10b981',
  other: '#64748b',
}

const LAYER_LABELS: Record<string, string> = {
  frontend: 'Frontend',
  backend: 'Backend',
  other: 'Other',
}

export function ArchitectureView() {
  const { repoId } = useParams<{ repoId: string }>()
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [layer, setLayer] = useState<string>('')
  const [selected, setSelected] = useState<string | null>(null)
  const theme = useThemeStore((s) => s.theme)
  const isDark = theme === 'dark'
  const graph = useQuery({ queryKey: ['graph', repoId], queryFn: () => intelApi.graph(repoId!), retry: false })
  const tree = useQuery({ queryKey: ['tree', repoId], queryFn: () => repoApi.tree(repoId!), retry: false })

  const layers = useMemo(
    () => [...new Set((graph.data?.nodes ?? []).map((n) => n.layer))].sort(),
    [graph.data],
  )

  const { nodes, edges } = useMemo(() => {
    if (!graph.data) return { nodes: [] as Node[], edges: [] as Edge[], neighborIds: new Set<string>() }
    const q = search.trim().toLowerCase()
    let visible = graph.data.nodes.filter((n) => n.id.toLowerCase().includes(q))
    if (layer) visible = visible.filter((n) => n.layer === layer)
    const ids = new Set(visible.map((n) => n.id))

    // neighbors of the selected node (for highlighting)
    const neighborIds = new Set<string>()
    if (selected) {
      for (const e of graph.data.edges) {
        if (e.source === selected && ids.has(e.target)) neighborIds.add(e.target)
        if (e.target === selected && ids.has(e.source)) neighborIds.add(e.source)
      }
    }

    const perRow = Math.ceil(Math.sqrt(visible.length)) || 1
    return {
      nodes: visible.map<Node>((n, i) => {
        const isSel = n.id === selected
        const dimmed = !!selected && !isSel && !neighborIds.has(n.id)
        return {
          id: n.id,
          data: { label: n.id.split('/').pop() },
          position: { x: (i % perRow) * 150, y: Math.floor(i / perRow) * 70 },
          style: {
            background: isDark ? '#111823' : '#ffffff',
            border: `1.5px solid ${isSel ? '#3b82f6' : LAYER_COLORS[n.layer] ?? LAYER_COLORS.other}`,
            borderRadius: 6,
            color: isDark ? '#e2e8f0' : '#0f172a',
            fontSize: 10,
            padding: 6,
            opacity: dimmed ? 0.35 : 1,
            boxShadow: isSel ? '0 0 0 3px rgba(59,130,246,0.25)' : undefined,
          },
        }
      }),
      edges: graph.data.edges
        .filter((e) => ids.has(e.source) && ids.has(e.target))
        .map<Edge>((e) => {
          const touchesSelection = !!selected && (e.source === selected || e.target === selected)
          return {
            id: `${e.source}->${e.target}`,
            source: e.source,
            target: e.target,
            animated: touchesSelection,
            style: {
              stroke: touchesSelection
                ? '#3b82f6'
                : e.evidence === 'inferred'
                  ? '#f59e0b66'
                  : isDark ? '#334155' : '#cbd5e1',
              strokeDasharray: e.evidence === 'inferred' ? '4 3' : undefined,
              opacity: selected && !touchesSelection ? 0.25 : 1,
            },
            title: `evidence: ${e.evidence}`,
          }
        }),
    }
  }, [graph.data, search, layer, selected, isDark])

  if (graph.isLoading) return <Spinner label="Building dependency graph..." />
  if (graph.isError)
    return <p className="text-sm text-muted">The architecture graph becomes available after indexing completes.</p>

  const flows = graph.data?.flow_frontend_backend ?? []
  const selNode = graph.data?.nodes.find((n) => n.id === selected)
  const selFile = tree.data?.find((f) => f.id === selected)
  const inDeg = graph.data?.edges.filter((e) => e.target === selected).length ?? 0
  const outDeg = graph.data?.edges.filter((e) => e.source === selected).length ?? 0

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3 text-xs text-muted">
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Filter nodes..."
          className="w-56 rounded-md border border-surface-border bg-surface px-3 py-1.5 text-xs text-content placeholder-content-faint focus:border-accent focus:outline-none"
        />
        <select
          value={layer}
          onChange={(e) => setLayer(e.target.value)}
          className="rounded-md border border-surface-border bg-surface px-2 py-1.5 text-xs text-content"
        >
          <option value="">All layers</option>
          {layers.map((l) => <option key={l} value={l}>{LAYER_LABELS[l] ?? l}</option>)}
        </select>
        {selected && (
          <button onClick={() => setSelected(null)} className="text-accent hover:underline">
            Clear selection
          </button>
        )}
        <span className="ml-auto flex items-center gap-3">
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-4 rounded-sm bg-surface-hover" /> static import
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-4 rounded-sm border border-dashed border-amber-500" /> inferred
          </span>
          <span>{nodes.length} nodes shown</span>
        </span>
      </div>

      <div className="relative h-[55vh] rounded-lg border border-surface-border bg-surface-raised">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodeClick={(_, node) => setSelected((prev) => (prev === node.id ? null : node.id))}
          fitView
          minZoom={0.05}
          nodesDraggable
        >
          <Background color={isDark ? '#1e2937' : '#e2e8f0'} gap={16} />
          <Controls />
        </ReactFlow>

        {/* selected node details panel */}
        {selNode && (
          <div className="absolute right-3 top-3 z-10 w-72 rounded-lg border border-surface-border bg-surface-raised p-4 shadow-lg">
            <div className="mb-2 flex items-start justify-between gap-2">
              <p className="break-all font-mono text-xs font-semibold text-content">{selNode.id}</p>
              <button onClick={() => setSelected(null)} className="shrink-0 text-faint hover:text-content" aria-label="Close">
                x
              </button>
            </div>
            <div className="mb-3 flex flex-wrap gap-1.5">
              <Chip tone="accent">{LAYER_LABELS[selNode.layer] ?? selNode.layer}</Chip>
              {selNode.is_test && <Chip tone="purple">test file</Chip>}
              {selFile?.language && <Chip>{selFile.language}</Chip>}
            </div>
            <dl className="space-y-1 text-xs text-muted">
              <div className="flex justify-between"><dt>Incoming (dependents)</dt><dd className="font-semibold text-content">{inDeg}</dd></div>
              <div className="flex justify-between"><dt>Outgoing (imports)</dt><dd className="font-semibold text-content">{outDeg}</dd></div>
            </dl>
            <button
              onClick={() => navigate(`/repos/${repoId}/files?file=${encodeURIComponent(selNode.id)}`)}
              className="mt-3 w-full rounded-md border border-surface-border px-2 py-1.5 text-xs text-accent transition-colors hover:bg-surface"
            >
              Open source file
            </button>
          </div>
        )}
      </div>

      {graph.data?.truncated && (
        <p className="text-xs text-amber-500">
          Graph is truncated to the first 400 files for rendering performance.
        </p>
      )}
      {flows.length > 0 && (
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-content">
            Frontend &rarr; backend flows (inferred from HTTP calls)
          </h3>
          <ul className="space-y-1 font-mono text-xs">
            {flows.slice(0, 20).map((f, i) => (
              <li key={i} className="text-muted">
                <span className="text-purple-600 dark:text-purple-300">{f.frontend_file}</span>
                {' -> '}
                <span className="text-emerald-600 dark:text-emerald-300">{f.endpoint_method} {f.endpoint_path}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  )
}

export function ImpactView() {
  const { repoId } = useParams<{ repoId: string }>()
  const navigate = useNavigate()
  const [path, setPath] = useState('')
  const [submitted, setSubmitted] = useState('')
  const tree = useQuery({ queryKey: ['tree', repoId], queryFn: () => repoApi.tree(repoId!), retry: false })
  const [fileFilter, setFileFilter] = useState('')
  const impact = useQuery({
    queryKey: ['impact', repoId, submitted],
    queryFn: () => intelApi.impact(repoId!, submitted, true),
    enabled: !!submitted,
    retry: false,
  })

  const fileOptions = (tree.data ?? []).filter((f) =>
    f.path.toLowerCase().includes(fileFilter.trim().toLowerCase()))

  return (
    <div className="space-y-6">
      <Card>
        <h3 className="mb-1 text-sm font-semibold text-content">Change impact analysis</h3>
        <p className="mb-4 text-xs text-muted">
          Select a file to see what depends on it (static import graph). Direct dependents are
          confirmed by actual imports; indirect ones follow the transitive graph. Dynamic/runtime
          usages cannot be detected by static analysis.
        </p>
        <div className="flex flex-col gap-2 sm:flex-row">
          <select
            value={path}
            onChange={(e) => setPath(e.target.value)}
            className="flex-1 rounded-md border border-surface-border bg-surface px-3 py-2 text-sm text-content"
          >
            <option value="">Select a file...</option>
            {fileOptions.map((f) => (
              <option key={f.id} value={f.path}>{f.path}</option>
            ))}
          </select>
          <button
            onClick={() => setSubmitted(path)}
            disabled={!path}
            className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-accent-hover disabled:opacity-50"
          >
            Analyze impact
          </button>
        </div>
        <input
          value={fileFilter}
          onChange={(e) => setFileFilter(e.target.value)}
          placeholder="Type to narrow the file list..."
          className="mt-2 w-full rounded-md border border-surface-border bg-surface px-3 py-1.5 text-xs text-content placeholder-content-faint focus:border-accent focus:outline-none"
        />
      </Card>

      {impact.isError && <ErrorBanner message="File not found in the dependency graph." />}
      {impact.data?.uncertainty_note && (
        <p className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-700 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
          {impact.data.uncertainty_note}
        </p>
      )}
      {impact.data?.ai_explanation && (
        <Card>
          <h4 className="mb-2 text-xs font-semibold uppercase text-muted">
            AI impact narrative
          </h4>
          <p className="whitespace-pre-wrap text-sm text-content">{impact.data.ai_explanation}</p>
        </Card>
      )}
      {impact.data && (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card>
            <h4 className="mb-2 text-xs font-semibold uppercase text-muted">
              Direct dependents ({impact.data.direct_dependents.length}) <span className="font-normal normal-case text-faint">confirmed imports</span>
            </h4>
            <FileList paths={impact.data.direct_dependents} color="text-red-600 dark:text-red-300" onOpen={navigate} repoId={repoId!} />
          </Card>
          <Card>
            <h4 className="mb-2 text-xs font-semibold uppercase text-muted">
              Indirect dependents ({impact.data.indirect_dependents.length}) <span className="font-normal normal-case text-faint">inferred</span>
            </h4>
            <FileList paths={impact.data.indirect_dependents} color="text-amber-600 dark:text-amber-300" onOpen={navigate} repoId={repoId!} />
          </Card>
          <Card>
            <h4 className="mb-2 text-xs font-semibold uppercase text-muted">
              Direct dependencies ({impact.data.direct_dependencies.length})
            </h4>
            <FileList paths={impact.data.direct_dependencies} color="text-emerald-600 dark:text-emerald-300" onOpen={navigate} repoId={repoId!} />
            <h4 className="mb-2 mt-4 text-xs font-semibold uppercase text-muted">Related tests</h4>
            <FileList paths={impact.data.related_tests} color="text-sky-600 dark:text-sky-300" onOpen={navigate} repoId={repoId!} />
          </Card>
        </div>
      )}
    </div>
  )
}

function FileList({
  paths, color, onOpen, repoId,
}: {
  paths: string[]
  color: string
  onOpen: (to: string) => void
  repoId: string
}) {
  if (paths.length === 0) return <p className="text-xs text-muted">None</p>
  return (
    <ul className="max-h-48 space-y-0.5 overflow-y-auto font-mono text-xs">
      {paths.map((p) => (
        <li key={p}>
          <button
            onClick={() => onOpen(`/repos/${repoId}/files?file=${encodeURIComponent(p)}`)}
            title={`Open ${p}`}
            className={`w-full truncate rounded px-1 py-0.5 text-left transition-colors hover:bg-surface ${color}`}
          >
            {p}
          </button>
        </li>
      ))}
    </ul>
  )
}
