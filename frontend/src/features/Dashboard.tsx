import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { useState } from 'react'
import { repoApi } from '../api/endpoints'
import type { Repository } from '../api/types'
import { Button, Card, ErrorBanner, Input, Spinner, StatusBadge } from '../components/ui'

function AddRepositoryForm() {
  const [url, setUrl] = useState('')
  const [cloudAi, setCloudAi] = useState(false)
  const [error, setError] = useState('')
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  const create = useMutation({
    mutationFn: () => repoApi.create(url, cloudAi),
    onSuccess: (repo) => {
      void queryClient.invalidateQueries({ queryKey: ['repositories'] })
      navigate(`/repos/${repo.id}`)
    },
    onError: (err) => setError(err instanceof Error ? err.message : 'Failed to add repository'),
  })

  return (
    <Card>
      <h2 className="mb-1 text-sm font-semibold text-content">Add a public GitHub repository</h2>
      <p className="mb-4 text-xs text-muted">
        Paste a repository URL, e.g. https://github.com/fastapi/fastapi
      </p>
      {error && <div className="mb-3"><ErrorBanner message={error} /></div>}
      <form
        className="flex gap-2"
        onSubmit={(e) => { e.preventDefault(); setError(''); create.mutate() }}
      >
        <Input
          placeholder="https://github.com/owner/repo"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
        />
        <Button type="submit" disabled={create.isPending || url.length < 10}>
          {create.isPending ? 'Adding...' : 'Analyze Repository'}
        </Button>
      </form>
      <label className="mt-3 flex items-start gap-2 text-xs text-muted">
        <input
          type="checkbox"
          checked={cloudAi}
          onChange={(e) => setCloudAi(e.target.checked)}
          className="mt-0.5 h-3.5 w-3.5 accent-sky-500"
        />
        <span>
          Allow cloud AI for this repository — its code snippets may be sent to the configured
          cloud provider (e.g. Groq). Leave unchecked to keep analysis local.
        </span>
      </label>
    </Card>
  )
}

function RepositoryRow({ repo }: { repo: Repository }) {
  const queryClient = useQueryClient()
  const remove = useMutation({
    mutationFn: () => repoApi.remove(repo.id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['repositories'] }),
  })
  const reanalyze = useMutation({
    mutationFn: () => repoApi.reanalyze(repo.id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['repositories'] }),
  })

  return (
    <div className="flex items-center justify-between rounded-lg border border-surface-border bg-surface-raised px-5 py-4">
      <div className="min-w-0">
        <Link to={`/repos/${repo.id}`} className="font-medium text-content hover:text-accent">
          {repo.display_name}
        </Link>
        <p className="mt-0.5 truncate text-xs text-muted">
          {repo.description || 'No description'}
        </p>
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted">
          <StatusBadge status={repo.status} />
          {repo.primary_language && <span>{repo.primary_language}</span>}
          {repo.file_count > 0 && <span>{repo.file_count} files</span>}
          {repo.frameworks.slice(0, 4).map((f) => (
            <span key={f} className="rounded bg-surface-border px-1.5 py-0.5 text-muted">{f}</span>
          ))}
        </div>
      </div>
      <div className="ml-4 flex shrink-0 gap-2">
        <Button variant="secondary" onClick={() => reanalyze.mutate()} disabled={reanalyze.isPending}>
          Re-analyze
        </Button>
        <Button variant="danger" onClick={() => remove.mutate()} disabled={remove.isPending}>
          Remove
        </Button>
      </div>
    </div>
  )
}

export default function Dashboard() {
  const repos = useQuery({ queryKey: ['repositories'], queryFn: repoApi.list })
  const [filter, setFilter] = useState('')

  const filtered = (repos.data ?? []).filter((repo) => {
    const f = filter.trim().toLowerCase()
    if (!f) return true
    return (
      repo.display_name.toLowerCase().includes(f) ||
      repo.description.toLowerCase().includes(f) ||
      repo.primary_language.toLowerCase().includes(f) ||
      repo.frameworks.some((fw) => fw.toLowerCase().includes(f))
    )
  })

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-content">Repositories</h1>
          <p className="text-sm text-muted">Index and analyze your codebases</p>
        </div>
        {repos.data && repos.data.length > 0 && (
          <div className="w-64">
            <Input
              placeholder="Filter by name, language, framework..."
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
        )}
      </div>
      <AddRepositoryForm />
      {repos.isLoading && <Spinner label="Loading repositories..." />}
      {repos.data && repos.data.length === 0 && (
        <p className="rounded-lg border border-dashed border-surface-border p-8 text-center text-sm text-muted">
          No repositories yet. Add one above to get started.
        </p>
      )}
      {repos.data && repos.data.length > 0 && filtered.length === 0 && (
        <p className="rounded-lg border border-dashed border-surface-border p-8 text-center text-sm text-muted">
          No repositories match &quot;{filter}&quot;.
        </p>
      )}
      <div className="space-y-3">
        {filtered.map((repo) => <RepositoryRow key={repo.id} repo={repo} />)}
      </div>
    </div>
  )
}
