import { useQuery } from '@tanstack/react-query'
import { NavLink, Outlet, useParams } from 'react-router-dom'
import { repoApi } from '../api/endpoints'
import { ErrorBanner, Spinner, StatusBadge } from '../components/ui'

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

export default function RepoDetail() {
  const { repoId } = useParams<{ repoId: string }>()
  const repo = useQuery({ queryKey: ['repo', repoId], queryFn: () => repoApi.get(repoId!) })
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

  const job = status.data
  const indexing = job && !['ready', 'failed'].includes(job.status)

  return (
    <div className="mx-auto max-w-6xl p-8">
      <div className="mb-6">
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-bold text-white">{repo.data!.display_name}</h1>
          <StatusBadge status={repo.data!.status} />
        </div>
        {repo.data!.description && (
          <p className="mt-1 text-sm text-slate-500">{repo.data!.description}</p>
        )}
        <a href={repo.data!.github_url} target="_blank" rel="noreferrer"
           className="mt-1 inline-block text-xs text-accent hover:underline">
          {repo.data!.github_url}
        </a>
      </div>

      {indexing && (
        <div className="mb-6 rounded-lg border border-blue-800 bg-blue-950/40 p-4">
          <div className="mb-2 flex items-center justify-between text-sm text-blue-200">
            <span>{job!.stage || job!.status}...</span>
            <span>{job!.progress}%</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-surface-border">
            <div className="h-full bg-accent transition-all" style={{ width: `${job!.progress}%` }} />
          </div>
        </div>
      )}
      {job?.status === 'failed' && (
        <div className="mb-6"><ErrorBanner message={`Indexing failed: ${job.error_message}`} /></div>
      )}

      <nav className="mb-6 flex gap-1 border-b border-surface-border">
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end={tab.end}
            className={({ isActive }) =>
              `-mb-px border-b-2 px-4 py-2 text-sm ${
                isActive ? 'border-accent text-white' : 'border-transparent text-slate-500 hover:text-slate-300'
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
