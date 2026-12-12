export interface Repository {
  id: string
  github_url: string
  repo_owner: string
  repo_name: string
  display_name: string
  description: string
  primary_language: string
  languages: Record<string, number>
  frameworks: string[]
  cloud_ai_allowed: boolean
  status: string
  file_count: number
  created_at: string
}

export interface JobStatus {
  id: string
  status: string
  stage: string
  progress: number
  error_message: string
}

export interface FileNode {
  id: string
  path: string
  language: string
  size_bytes: number
  is_test: boolean
  is_config: boolean
  layer: string
}

export interface Symbol {
  id: string
  name: string
  kind: string
  line_start: number
  line_end: number
  signature: string
  parent_name: string
  file_path: string
  language: string
}

export interface Endpoint {
  id: string
  method: string
  path: string
  framework: string
  line_start: number
  file_path: string
  file_id: string
}

export interface DbModel {
  id: string
  name: string
  table_name: string
  orm: string
  columns: { name: string; type: string }[]
  line_start: number
  file_path: string
}

export interface GraphPayload {
  nodes: { id: string; file_id: string; language: string; layer: string; is_test: boolean }[]
  edges: { source: string; target: string; evidence: string }[]
  truncated: boolean
  flow_frontend_backend: {
    frontend_file: string
    endpoint_method: string
    endpoint_path: string
    endpoint_file_id: string
  }[]
}

export interface ImpactReport {
  file_path: string
  direct_dependents: string[]
  indirect_dependents: string[]
  total_affected: number
  direct_dependencies: string[]
  related_tests: string[]
  endpoints_in_file: { method: string; path: string; file_path: string }[]
  ai_explanation?: string
  uncertainty_note?: string
}

export interface SearchResults {
  query: string
  symbols: { name: string; kind: string; file_path: string; line: number; signature: string }[]
  files: { id: string; path: string; language: string }[]
}

export interface AssistantAnswer {
  answer: string
  citations: { file_path: string; line: number | null }[]
  dropped_citations: { file_path: string; line: number | null }[]
  provider: string
  model: string
  uncertainty_note: string
  latency_ms: number
  context_files: string[]
}

export interface RepoStats {
  files: number
  symbols: number
  endpoints: number
  models: number
  test_files: number
  layers: Record<string, number>
}

export interface RepoOverview {
  readme: { path: string; excerpt: string } | null
  directories: { dir: string; files: number; bytes: number; languages: [string, number][] }[]
  largest_files: { path: string; size_bytes: number; language: string }[]
  total_files: number
  code_files: number
  doc_files: number
}

export type ProviderStatusMap = Record<string, { configured: boolean; cloud: boolean; healthy?: boolean }> & {
  _cloud_enabled?: boolean
}

export interface RepoMetadata {
  identity: {
    full_name: string
    owner: string
    description: string
    github_url: string
    default_branch: string
    license: string
    stars: number
    open_issues: number
  }
  dates: {
    created_at: string | null
    updated_at: string | null
    pushed_at: string | null
    indexed_at: string
    note: string
  }
  languages: Record<string, number>
  primary_language: string
  frameworks: string[]
  test_frameworks: string[]
  dependencies: Record<string, Record<string, string>>
  counts: {
    files: number
    directories: number
    symbols: number
    api_endpoints: number
    db_models: number
    test_files: number
    layers: Record<string, number>
  }
  test_files: string[]
}

export interface TestFile {
  path: string
  language: string
  size_bytes: number
  exercises: string[]
}

export interface CoverageGap {
  path: string
  language: string
  dependents: number
}

export interface TestInventory {
  test_files: TestFile[]
  total: number
  coverage_gaps: CoverageGap[]
}

export interface TestRecommendation {
  file_path: string
  recommendation: string
  provider: string
  model: string
  latency_ms: number
  uncertainty_note: string
}

export interface DocSection {
  title: string
  markdown: string
}

export interface DocsPayload {
  generated_at_version: string
  sections: DocSection[]
}
