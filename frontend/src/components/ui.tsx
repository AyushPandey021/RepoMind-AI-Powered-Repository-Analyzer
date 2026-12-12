import { useState, type FormEvent, type ReactNode } from 'react'
import { useToastStore } from '../stores/toastStore'

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <div className={`rounded-lg border border-surface-border bg-surface-raised p-5 ${className}`}>
      {children}
    </div>
  )
}

export function Button({
  children, onClick, type = 'button', variant = 'primary', disabled, className = '',
}: {
  children: ReactNode
  onClick?: () => void
  type?: 'button' | 'submit'
  variant?: 'primary' | 'secondary' | 'danger'
  disabled?: boolean
  className?: string
}) {
  const styles = {
    primary: 'bg-accent hover:bg-accent-hover text-white',
    secondary: 'bg-surface-border text-content hover:bg-surface-hover',
    danger: 'bg-red-600 hover:bg-red-700 text-white dark:bg-red-800 dark:hover:bg-red-700',
  }
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={`rounded-md px-4 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${styles[variant]} ${className}`}
    >
      {children}
    </button>
  )
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  const { className = '', ...rest } = props
  return (
    <input
      {...rest}
      className={`w-full rounded-md border border-surface-border bg-surface px-3 py-2 text-sm text-content placeholder-content-faint focus:border-accent focus:outline-none ${className}`}
    />
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-muted">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-content-faint border-t-accent" />
      {label ?? 'Loading...'}
    </div>
  )
}

const STATUS_STYLES: Record<string, string> = {
  ready: 'bg-green-100 text-green-800 border-green-300 dark:bg-green-900/40 dark:text-green-300 dark:border-green-700',
  failed: 'bg-red-100 text-red-800 border-red-300 dark:bg-red-900/40 dark:text-red-300 dark:border-red-700',
  queued: 'bg-surface-hover text-muted border-surface-border',
  fetching: 'bg-blue-100 text-blue-800 border-blue-300 dark:bg-blue-900/40 dark:text-blue-300 dark:border-blue-700',
  scanning: 'bg-blue-100 text-blue-800 border-blue-300 dark:bg-blue-900/40 dark:text-blue-300 dark:border-blue-700',
  parsing: 'bg-yellow-100 text-yellow-800 border-yellow-300 dark:bg-yellow-900/40 dark:text-yellow-300 dark:border-yellow-700',
  indexing: 'bg-yellow-100 text-yellow-800 border-yellow-300 dark:bg-yellow-900/40 dark:text-yellow-300 dark:border-yellow-700',
  pending: 'bg-surface-hover text-muted border-surface-border',
}

export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLES[status] ?? STATUS_STYLES.queued}`}>
      {status}
    </span>
  )
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
      {message}
    </div>
  )
}

export function useFormField<T>(initial: T) {
  const [value, setValue] = useState<T>(initial)
  return { value, onChange: (e: FormEvent<HTMLInputElement | HTMLTextAreaElement>) => setValue(e.currentTarget.value as T), setValue }
}

/* ------------------------------------------------------------------ */
/* Design-system additions                                             */
/* ------------------------------------------------------------------ */

/** Skeleton placeholder block. Width/height via className. */
export function Skeleton({ className = '' }: { className?: string }) {
  return <div className={`animate-pulse rounded-md bg-surface-hover ${className}`} />
}

/** Card-shaped loading skeleton for dashboard/overview sections. */
export function SkeletonCard({ className = '' }: { className?: string }) {
  return (
    <div className={`rounded-lg border border-surface-border bg-surface-raised p-5 ${className}`}>
      <Skeleton className="h-3 w-24" />
      <Skeleton className="mt-3 h-7 w-16" />
    </div>
  )
}

/** Empty-state block with an icon, title and hint. */
export function EmptyState({
  title, hint, icon, action,
}: { title: string; hint?: string; icon?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-surface-border px-6 py-10 text-center">
      {icon && <div className="text-content-faint">{icon}</div>}
      <p className="text-sm font-medium text-content">{title}</p>
      {hint && <p className="max-w-md text-xs text-muted">{hint}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}

/** Small colored chip/badge. */
export function Chip({
  children, tone = 'neutral', className = '',
}: { children: ReactNode; tone?: 'neutral' | 'accent' | 'success' | 'warning' | 'danger' | 'purple'; className?: string }) {
  const tones = {
    neutral: 'border-surface-border bg-surface text-muted',
    accent: 'border-sky-300 bg-sky-500/10 text-sky-700 dark:border-sky-800 dark:text-sky-300',
    success: 'border-emerald-300 bg-emerald-500/10 text-emerald-700 dark:border-emerald-800 dark:text-emerald-400',
    warning: 'border-amber-300 bg-amber-500/10 text-amber-700 dark:border-amber-800 dark:text-amber-400',
    danger: 'border-red-300 bg-red-500/10 text-red-700 dark:border-red-800 dark:text-red-300',
    purple: 'border-purple-300 bg-purple-500/10 text-purple-700 dark:border-purple-800 dark:text-purple-300',
  }
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${tones[tone]} ${className}`}>
      {children}
    </span>
  )
}

/** Clickable statistic card with hover lift and optional footer content. */
export function StatCard({
  label, value, icon, onClick, loading,
}: { label: string; value: number | string; icon?: ReactNode; onClick?: () => void; loading?: boolean }) {
  const clickable = !!onClick
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={!clickable}
      className={`group rounded-lg border border-surface-border bg-surface-raised p-4 text-left transition-all motion-safe:duration-150 ${
        clickable ? 'hover:-translate-y-0.5 hover:border-accent/50 hover:shadow-md focus-visible:border-accent focus-visible:outline-none' : 'cursor-default'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-medium text-muted">{label}</p>
        {icon && <span className="text-content-faint transition-colors group-hover:text-accent">{icon}</span>}
      </div>
      {loading ? (
        <Skeleton className="mt-2 h-7 w-12" />
      ) : (
        <p className="mt-1 text-2xl font-bold tabular-nums text-content">{value}</p>
      )}
    </button>
  )
}

/** Clipboard copy with a toast confirmation; falls back for non-secure contexts. */
export async function copyText(text: string, successMessage = 'Copied to clipboard'): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text)
      useToastStore.getState().push(successMessage, 'success')
      return true
    }
  } catch {
    /* fall through to the legacy path */
  }
  try {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.setAttribute('readonly', '')
    ta.style.position = 'fixed'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(ta)
    if (ok) useToastStore.getState().push(successMessage, 'success')
    return ok
  } catch {
    return false
  }
}

/** Floating toast notifications, rendered once by Layout. */
export function Toaster() {
  const toasts = useToastStore((s) => s.toasts)
  const dismiss = useToastStore((s) => s.dismiss)
  if (toasts.length === 0) return null
  const tone = {
    success: 'border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-700 dark:bg-emerald-950 dark:text-emerald-200',
    error: 'border-red-300 bg-red-50 text-red-800 dark:border-red-700 dark:bg-red-950 dark:text-red-200',
    info: 'border-surface-border bg-surface-raised text-content',
  }
  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex flex-col gap-2" role="status" aria-live="polite">
      {toasts.map((t) => (
        <button
          key={t.id}
          onClick={() => dismiss(t.id)}
          className={`pointer-events-auto max-w-sm rounded-lg border px-4 py-2.5 text-left text-sm shadow-lg motion-safe:animate-[toast-in_180ms_ease-out] ${tone[t.kind]}`}
        >
          {t.message}
        </button>
      ))}
    </div>
  )
}
