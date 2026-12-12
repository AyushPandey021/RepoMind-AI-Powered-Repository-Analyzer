import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { NavLink, Outlet, useParams } from 'react-router-dom'
import { repoApi, intelApi } from '../api/endpoints'
import { Chip, ErrorBanner, Spinner, StatusBadge, copyText } from '../components/ui'
import { toast } from '../stores/toastStore'

const TABS = [
  { to: '', label: 'Overview', end: true },
  { to: 'files', label: 'Files' },
  { to: 'intelligence', label: 'Code Intelligence' },
  { to: 'architecture', label: 'Architecture' },
  { to: 'assistant', label: 'AI Assistant' },
  { to: 'tests', label: 'Tests' },
  { to: 'docs', label: 'Docs' },
  { to: 'impact', label: 'Change Impact' },
]

function formatDate(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString()
}

export default function RepoDetail() {
  const { repoId } = useParams<{ repoId: string }>()
  const queryClient = useQueryClient()
  const repo = useQuery({ queryKey: ['repo', repoId], queryFn: () => repoApi.get(repoId!) })
  // shared cache with the Overview metadata card
  const meta = useQuery({
    queryKey: ['repo-metadata', repoId],
    queryFn: () => intelApi.metadata(repoId!),
    retry: false,
  })
  const toggleCloud = useMutation({
    mutationFn: (enabled: boolean) => repoApi.update(repoId!, { cloud_ai_allowed: enabled }),
    onSuccess: (updated) => {
      queryClient.setQueryData(['repo', repoId], updated)
      void queryClient.invalidateQueries({ queryKey: ['repositories'] })
      toast(`Cloud AI ${updated.cloud_ai_allowed ? 'enabled' : 'disabled'} for this repository`, 'success')
    },
    onError: () => toast('Could not update the cloud AI setting', 'error'),
  })
  const reanalyze = useMutation({
    mutationFn: () => repoApi.reanalyze(repoId!),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['repositories'] })
      void queryClient.invalidateQueries({ queryKey: ['repo-status', repoId] })
      toast('Re-analysis started', 'success')
    },
    onError: () => toast('Could not start re-analysis', 'error'),
  })
  const status = useQuery({
    queryKey: ['repo-status', repoId],
    queryFn: () => repoApi.status(repoId!),
    enabled: !!repo.data,
    refetchInterval: (q) => {
      const s = q.state.data?.status
      return s && !['ready', 'failed'].includes(s) ? 1500 : false
    },
  })

  if (repo.isLoading) return <div className="p-8"><Spinner label="Loading repository..." /></div>
  if (repo.isError) return <div className="p-8"><ErrorBanner message={String(repo.error)} /></div>

  const r = repo.data!
  const job = status.data
  const indexing = job && !['ready', 'failed'].includes(job.status)
  const indexedAt = meta.data?.dates.indexed_at ?? null

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
      {/* ---------- repository header ---------- */}
      <div className="mb-6">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <h1 className="text-xl font-bold tracking-tight text-content">
            <span className="text-muted">{r.repo_owner}</span>
            <span className="mx-1 text-content-faint">/</span>
            {r.repo_name}
          </h1>
          <StatusBadge status={r.status} />
          <button
            onClick={() => toggleCloud.mutate(!r.cloud_ai_allowed)}
            disabled={toggleCloud.isPending}
            title="Allow sending code snippets to cloud AI providers for this repository"
            className={`rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors ${
              r.cloud_ai_allowed
                ? 'border-emerald-300 bg-emerald-500/10 text-emerald-700 dark:border-emerald-800 dark:text-emerald-400'
                : 'border-surface-border bg-surface text-muted hover:text-content'
            }`}
          >
            Cloud AI {r.cloud_ai_allowed ? 'ON' : 'OFF'}
          </button>
        </div>

        {r.description && (
          <p className="mt-1.5 max-w-3xl text-sm text-muted">{r.description}</p>
        )}

        <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted">
          <a href={r.github_url} target="_blank" rel="noreferrer"
             className="inline-flex items-center gap-1.5 text-accent hover:underline">
            <svg width={12} height={12} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden>
              <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
              <path d="M15 3h6v6" /><path d="M10 14L21 3" />
            </svg>
            View on GitHub
          </a>
          {r.primary_language && <Chip>{r.primary_language}</Chip>}
          {r.file_count > 0 && <span>{r.file_count.toLocaleString()} files indexed</span>}
          {indexedAt && <span title="Time of the last completed analysis">Last analyzed: {formatDate(indexedAt)}</span>}
          <button
            onClick={() => void copyText(r.github_url, 'GitHub URL copied')}
            className="text-faint transition-colors hover:text-content"
          >
            Copy URL
          </button>
          <button
            onClick={() => reanalyze.mutate()}
            disabled={reanalyze.isPending || !!indexing}
            className="inline-flex items-center gap-1 font-medium text-accent transition-colors hover:text-accent-hover disabled:opacity-50"
          >
            <svg width={12} height={12} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden>
              <polyline points="23 4 23 10 17 10" />
              <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
            </svg>
            {reanalyze.isPending ? 'Starting...' : 'Re-analyze'}
          </button>
        </div>
      </div>

      {/* ---------- indexing progress ---------- */}
      {indexing && (
        <div className="mb-6 rounded-lg border border-blue-300 bg-blue-50 p-4 dark:border-blue-800 dark:bg-blue-950/40">
          <div className="mb-2 flex items-center justify-between text-sm text-blue-700 dark:text-blue-200">
            <span>{job!.stage || job!.status}...</span>
            <span className="tabular-nums">{job!.progress}%</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-surface-border">
            <div className="h-full bg-accent transition-all motion-safe:duration-300" style={{ width: `${job!.progress}%` }} />
          </div>
        </div>
      )}
      {job?.status === 'failed' && (
        <div className="mb-6"><ErrorBanner message={`Indexing failed: ${job.error_message}`} /></div>
      )}

      {/* ---------- tabs ---------- */}
      <nav className="mb-6 flex gap-1 overflow-x-auto border-b border-surface-border">
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end={tab.end}
            className={({ isActive }) =>
              `-mb-px shrink-0 whitespace-nowrap border-b-2 px-4 py-2 text-sm transition-colors ${
                isActive
                  ? 'border-accent font-medium text-content'
                  : 'border-transparent text-muted hover:text-content'
              }`
            }
          >
            {tab.label}
          </NavLink>
        ))}
      </nav>

      <Outlet />
    </div>
  )
}
