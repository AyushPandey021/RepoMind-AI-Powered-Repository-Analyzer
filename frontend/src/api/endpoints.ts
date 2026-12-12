import { api } from './client'
import type {
  AssistantAnswer,
  DbModel,
  DocsPayload,
  Endpoint,
  FileNode,
  GraphPayload,
  ImpactReport,
  JobStatus,
  Repository,
  RepoOverview,
  RepoMetadata,
  RepoStats,
  ProviderStatusMap,
  SearchResults,
  Symbol,
  TestInventory,
  TestRecommendation,
} from './types'

export const authApi = {
  register: (email: string, password: string) =>
    api.post<{ access_token: string; refresh_token: string; user: { id: string; email: string; role: string } }>(
      '/api/v1/auth/register', { email, password }),
  login: (email: string, password: string) =>
    api.post<{ access_token: string; refresh_token: string; user: { id: string; email: string; role: string } }>(
      '/api/v1/auth/login', { email, password }),
  me: () => api.get<{ id: string; email: string; role: string }>('/api/v1/auth/me'),
  guest: () =>
    api.post<{ access_token: string; refresh_token: string; user: { id: string; email: string; role: string } }>(
      '/api/v1/auth/guest'),
}

export const repoApi = {
  list: () => api.get<Repository[]>('/api/v1/repositories'),
  get: (id: string) => api.get<Repository>(`/api/v1/repositories/${id}`),
  create: (url: string, cloudAiAllowed = false) =>
    api.post<Repository>('/api/v1/repositories', { url, cloud_ai_allowed: cloudAiAllowed }),
  update: (id: string, body: { cloud_ai_allowed: boolean }) =>
    api.patch<Repository>(`/api/v1/repositories/${id}`, body),
  remove: (id: string) => api.delete<void>(`/api/v1/repositories/${id}`),
  reanalyze: (id: string) => api.post<Repository>(`/api/v1/repositories/${id}/reanalyze`),
  status: (id: string) => api.get<JobStatus>(`/api/v1/repositories/${id}/status`),
  tree: (id: string) => api.get<FileNode[]>(`/api/v1/repositories/${id}/tree`),
  file: (id: string, fileId: string) =>
    api.get<{ id: string; path: string; language: string; content: string; size_bytes: number; is_test: boolean }>(
      `/api/v1/repositories/${id}/files/${fileId}`),
}

export const intelApi = {
  metadata: (id: string) => api.get<RepoMetadata>(`/api/v1/repos/${id}/metadata`),
  symbols: (id: string, params?: { kind?: string; q?: string }) => {
    const qs = new URLSearchParams()
    if (params?.kind) qs.set('kind', params.kind)
    if (params?.q) qs.set('q', params.q)
    return api.get<Symbol[]>(`/api/v1/repos/${id}/symbols?${qs}`)
  },
  endpoints: (id: string) => api.get<Endpoint[]>(`/api/v1/repos/${id}/endpoints`),
  models: (id: string) => api.get<DbModel[]>(`/api/v1/repos/${id}/models`),
  stats: (id: string) => api.get<RepoStats>(`/api/v1/repos/${id}/stats`),
  overview: (id: string) => api.get<RepoOverview>(`/api/v1/repos/${id}/overview`),
  graph: (id: string) => api.get<GraphPayload>(`/api/v1/repos/${id}/graph`),
  impact: (id: string, path: string, explain = false) =>
    api.get<ImpactReport>(`/api/v1/repos/${id}/impact/${encodeURIComponent(path)}?explain=${explain}`),
  search: (id: string, q: string) =>
    api.get<SearchResults>(`/api/v1/repos/${id}/search?q=${encodeURIComponent(q)}`),
  tests: (id: string) => api.get<TestInventory>(`/api/v1/repos/${id}/tests`),
  testRecommendations: (id: string, filePath: string) =>
    api.get<TestRecommendation>(`/api/v1/repos/${id}/tests/recommendations?file_path=${encodeURIComponent(filePath)}`),
  docs: (id: string) => api.get<DocsPayload>(`/api/v1/repos/${id}/docs`),
}

export const assistantApi = {
  ask: (id: string, question: string, sessionId?: string,
        history?: { role: 'user' | 'assistant'; content: string }[]) =>
    api.post<AssistantAnswer>(`/api/v1/repos/${id}/assistant/query`, {
      question, session_id: sessionId, history: history ?? [],
    }),
  providerStatus: () => api.get<ProviderStatusMap>('/api/v1/assistant/providers/status'),
}
