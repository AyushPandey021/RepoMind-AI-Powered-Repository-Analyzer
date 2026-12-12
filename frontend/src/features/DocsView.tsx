import { Fragment, useState, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import { intelApi } from '../api/endpoints'
import { Card, Spinner, copyText } from '../components/ui'
import type { DocSection } from '../api/types'

/** Minimal markdown renderer for generated docs: headings, bullets, tables, inline code/bold. */
function inline(text: string, keyPrefix: string): ReactNode[] {
  const parts: ReactNode[] = []
  const re = /(`[^`]+`|\*\*[^*]+\*\*)/g
  let last = 0
  let m: RegExpExecArray | null
  let i = 0
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) parts.push(text.slice(last, m.index))
    const token = m[0]
    if (token.startsWith('`')) {
      parts.push(
        <code key={`${keyPrefix}-c${i}`} className="rounded bg-surface-hover px-1 font-mono text-xs text-sky-600 dark:text-sky-300">
          {token.slice(1, -1)}
        </code>,
      )
    } else {
      parts.push(<strong key={`${keyPrefix}-b${i}`} className="text-content">{token.slice(2, -2)}</strong>)
    }
    last = m.index + token.length
    i += 1
  }
  if (last < text.length) parts.push(text.slice(last))
  return parts
}

function Markdown({ text }: { text: string }) {
  const lines = text.split('\n')
  const out: ReactNode[] = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (line.startsWith('|') && i + 1 < lines.length && /^\|[-\s|]+\|$/.test(lines[i + 1])) {
      // markdown table
      const header = line.split('|').slice(1, -1).map((c) => c.trim())
      i += 2
      const rows: string[][] = []
      while (i < lines.length && lines[i].startsWith('|')) {
        rows.push(lines[i].split('|').slice(1, -1).map((c) => c.trim()))
        i += 1
      }
      out.push(
        <table key={`t${i}`} className="mb-3 w-full text-left text-xs">
          <thead>
            <tr className="border-b border-surface-border text-muted">
              {header.map((h, hi) => <th key={hi} className="py-1 pr-4">{inline(h, `h${hi}`)}</th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, ri) => (
              <tr key={ri} className="border-b border-surface-border">
                {r.map((c, ci) => <td key={ci} className="py-1 pr-4 text-content">{inline(c, `r${ri}c${ci}`)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>,
      )
      continue
    }
    if (line.startsWith('### ')) {
      out.push(<h4 key={i} className="mb-1 mt-3 text-sm font-semibold text-content">{inline(line.slice(4), `h4${i}`)}</h4>)
    } else if (line.startsWith('## ')) {
      out.push(<h3 key={i} className="mb-2 mt-3 text-base font-semibold text-content">{inline(line.slice(3), `h3${i}`)}</h3>)
    } else if (line.startsWith('- ')) {
      out.push(
        <p key={i} className="ml-4 text-sm text-content before:mr-2 before:text-faint before:content-['•']">
          {inline(line.slice(2), `li${i}`)}
        </p>,
      )
    } else if (line.startsWith('_') && line.endsWith('_') && line.length > 2) {
      out.push(<p key={i} className="text-xs italic text-muted">{line.slice(1, -1)}</p>)
    } else if (line.trim() === '') {
      // spacing handled by margins
    } else {
      out.push(<p key={i} className="text-sm text-content">{inline(line, `p${i}`)}</p>)
    }
    i += 1
  }
  return <>{out.map((node, idx) => <Fragment key={idx}>{node}</Fragment>)}</>
}

export function DocsView() {
  const { repoId = '' } = useParams()
  const queryClient = useQueryClient()
  const [query, setQuery] = useState('')
  const docs = useQuery({
    queryKey: ['docs', repoId],
    queryFn: () => intelApi.docs(repoId),
    retry: false,
  })

  if (docs.isLoading) return <Spinner label="Generating documentation from the index..." />
  if (docs.isError)
    return <p className="text-sm text-muted">Documentation becomes available after indexing completes.</p>

  const q = query.trim().toLowerCase()
  const visible = docs.data!.sections.filter(
    (s) => !q || s.title.toLowerCase().includes(q) || s.markdown.toLowerCase().includes(q),
  )

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search documentation..."
          className="w-full max-w-xs rounded-md border border-surface-border bg-surface px-3 py-1.5 text-xs text-content placeholder-content-faint focus:border-accent focus:outline-none"
        />
        <button
          onClick={() => {
            void queryClient.invalidateQueries({ queryKey: ['docs', repoId] })
            void queryClient.refetchQueries({ queryKey: ['docs', repoId] })
          }}
          disabled={docs.isFetching}
          className="rounded-md border border-surface-border px-2.5 py-1.5 text-xs text-muted transition-colors hover:bg-surface hover:text-content disabled:opacity-50"
        >
          {docs.isFetching ? 'Regenerating...' : 'Regenerate'}
        </button>
        <span className="ml-auto text-xs text-muted">
          Deterministic — every statement traces back to indexed facts. Snapshot{' '}
          {docs.data!.generated_at_version.slice(0, 8)}.
        </span>
      </div>
      {visible.length === 0 && (
        <p className="rounded-lg border border-dashed border-surface-border p-6 text-center text-sm text-muted">
          No documentation sections match &quot;{query}&quot;.
        </p>
      )}
      {visible.map((section: DocSection) => (
        <Card key={section.title}>
          <div className="mb-3 flex items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-content">{section.title}</h2>
            <button
              onClick={() => void copyText(section.markdown, 'Section copied')}
              className="shrink-0 rounded px-1.5 py-0.5 text-[11px] text-faint transition-colors hover:bg-surface hover:text-content"
            >
              Copy
            </button>
          </div>
          <Markdown text={section.markdown} />
        </Card>
      ))}
    </div>
  )
}
