import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import ReactFlow, { Background, Controls, type Edge, type Node } from 'reactflow'
import 'reactflow/dist/style.css'
import { intelApi, repoApi } from '../api/endpoints'
import { Card, ErrorBanner, Spinner } from '../components/ui'
import { useThemeStore } from '../stores/themeStore'

const LAYER_COLORS: Record<string, string> = {
  frontend: '#8b5cf6',
  backend: '#10b981',
  other: '#64748b',
}

export function ArchitectureView() {
  const { repoId } = useParams<{ repoId: string }>()
  const [search, setSearch] = useState('')
  const theme = useThemeStore((s) => s.theme)
  const isDark = theme === 'dark'
  const graph = useQuery({ queryKey: ['graph', repoId], queryFn: () => intelApi.graph(repoId!), retry: false })

  const { nodes, edges } = useMemo(() => {
    if (!graph.data) return { nodes: [] as Node[], edges: [] as Edge[] }
    const visible = graph.data.nodes.filter((n) => n.id.includes(search))
    const ids = new Set(visible.map((n) => n.id))
    // deterministic grid layout, grouped by layer
    const perRow = Math.ceil(Math.sqrt(visible.length)) || 1
    return {
      nodes: visible.map<Node>((n, i) => ({
        id: n.id,
        data: { label: n.id.split('/').pop() },
        position: { x: (i % perRow) * 150, y: Math.floor(i / perRow) * 70 },
        style: {
          background: isDark ? '#111823' : '#ffffff',
          border: `1px solid ${LAYER_COLORS[n.layer] ?? LAYER_COLORS.other}`,
          borderRadius: 6,
          color: isDark ? '#e2e8f0' : '#0f172a',
          fontSize: 10,
          padding: 6,
        },
      })),
      edges: graph.data.edges
        .filter((e) => ids.has(e.source) && ids.has(e.target))
        .map<Edge>((e) => ({
          id: `${e.source}->${e.target}`,
          source: e.source,
          target: e.target,
          animated: false,
          style: {
            stroke: e.evidence === 'inferred' ? '#f59e0b66' : isDark ? '#334155' : '#cbd5e1',
            strokeDasharray: e.evidence === 'inferred' ? '4 3' : undefined,
          },
          title: `evidence: ${e.evidence}`,
        })),
    }
  }, [graph.data, search, isDark])

  if (graph.isLoading) return <Spinner label="Building dependency graph..." />
  if (graph.isError)
    return <p className="text-sm text-muted">The architecture graph becomes available after indexing completes.</p>

  const flows = graph.data?.flow_frontend_backend ?? []

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-4 text-xs text-muted">
        <Input_ value={search} onChange={setSearch} />
        <span className="flex items-center gap-1">
          <span className="inline-block h-2 w-4 rounded-sm bg-surface-hover" /> static import
        </span>
        <span className="flex items-center gap-1">
          <span className="inline-block h-2 w-4 rounded-sm border border-dashed border-amber-500" /> inferred
        </span>
        <span>{graph.data?.nodes.length} nodes</span>
      </div>
      <div className="h-[55vh] rounded-lg border border-surface-border bg-surface-raised">
        <ReactFlow nodes={nodes} edges={edges} fitView minZoom={0.05} nodesDraggable>
          <Background color={isDark ? '#1e2937' : '#e2e8f0'} gap={16} />
          <Controls />
        </ReactFlow>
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

function Input_({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <input
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder="Filter nodes..."
      className="w-64 rounded-md border border-surface-border bg-surface px-3 py-1.5 text-xs text-content placeholder-content-faint focus:border-accent focus:outline-none"
    />
  )
}

export function ImpactView() {
  const { repoId } = useParams<{ repoId: string }>()
  const [path, setPath] = useState('')
  const [submitted, setSubmitted] = useState('')
  const tree = useQuery({ queryKey: ['tree', repoId], queryFn: () => repoApi.tree(repoId!), retry: false })
  const impact = useQuery({
    queryKey: ['impact', repoId, submitted],
    queryFn: () => intelApi.impact(repoId!, submitted, true),
    enabled: !!submitted,
    retry: false,
  })

  return (
    <div className="space-y-6">
      <Card>
        <h3 className="mb-1 text-sm font-semibold text-content">Change impact analysis</h3>
        <p className="mb-4 text-xs text-muted">
          Select a file to see what depends on it (static import graph). Dynamic/runtime usages cannot be
          detected by static analysis.
        </p>
        <div className="flex gap-2">
          <select
            value={path}
            onChange={(e) => setPath(e.target.value)}
            className="flex-1 rounded-md border border-surface-border bg-surface px-3 py-2 text-sm text-content"
          >
            <option value="">Select a file...</option>
            {(tree.data ?? []).map((f) => (
              <option key={f.id} value={f.path}>{f.path}</option>
            ))}
          </select>
          <button
            onClick={() => setSubmitted(path)}
            disabled={!path}
            className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-50"
          >
            Analyze impact
          </button>
        </div>
      </Card>

      {impact.isError && <ErrorBanner message="File not found in the dependency graph." />}
      {impact.data?.uncertainty_note && (
        <p className="text-xs text-amber-500">{impact.data.uncertainty_note}</p>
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
        <div className="grid grid-cols-3 gap-4">
          <Card>
            <h4 className="mb-2 text-xs font-semibold uppercase text-muted">
              Direct dependents ({impact.data.direct_dependents.length})
            </h4>
            <FileList paths={impact.data.direct_dependents} color="text-red-600 dark:text-red-300" />
          </Card>
          <Card>
            <h4 className="mb-2 text-xs font-semibold uppercase text-muted">
              Indirect dependents ({impact.data.indirect_dependents.length})
            </h4>
            <FileList paths={impact.data.indirect_dependents} color="text-amber-600 dark:text-amber-300" />
          </Card>
          <Card>
            <h4 className="mb-2 text-xs font-semibold uppercase text-muted">
              Direct dependencies ({impact.data.direct_dependencies.length})
            </h4>
            <FileList paths={impact.data.direct_dependencies} color="text-emerald-600 dark:text-emerald-300" />
            <h4 className="mb-2 mt-4 text-xs font-semibold uppercase text-muted">Related tests</h4>
            <FileList paths={impact.data.related_tests} color="text-sky-600 dark:text-sky-300" />
          </Card>
        </div>
      )}
    </div>
  )
}

function FileList({ paths, color }: { paths: string[]; color: string }) {
  if (paths.length === 0) return <p className="text-xs text-muted">None</p>
  return (
    <ul className="max-h-48 space-y-1 overflow-y-auto font-mono text-xs">
      {paths.map((p) => <li key={p} className={color}>{p}</li>)}
    </ul>
  )
}
