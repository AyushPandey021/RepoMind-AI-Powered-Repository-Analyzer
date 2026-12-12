import { useState, type FormEvent, type ReactNode } from 'react'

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
    secondary: 'bg-surface-border hover:bg-slate-700 text-slate-200',
    danger: 'bg-red-800 hover:bg-red-700 text-white',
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
      className={`w-full rounded-md border border-surface-border bg-surface px-3 py-2 text-sm text-slate-200 placeholder-slate-500 focus:border-accent focus:outline-none ${className}`}
    />
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-slate-400">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-600 border-t-accent" />
      {label ?? 'Loading...'}
    </div>
  )
}

const STATUS_STYLES: Record<string, string> = {
  ready: 'bg-green-900/40 text-green-300 border-green-700',
  failed: 'bg-red-900/40 text-red-300 border-red-700',
  queued: 'bg-slate-800 text-slate-300 border-slate-600',
  fetching: 'bg-blue-900/40 text-blue-300 border-blue-700',
  scanning: 'bg-blue-900/40 text-blue-300 border-blue-700',
  parsing: 'bg-yellow-900/40 text-yellow-300 border-yellow-700',
  indexing: 'bg-yellow-900/40 text-yellow-300 border-yellow-700',
  pending: 'bg-slate-800 text-slate-300 border-slate-600',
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
    <div className="rounded-md border border-red-800 bg-red-950/50 px-4 py-3 text-sm text-red-300">
      {message}
    </div>
  )
}

export function useFormField<T>(initial: T) {
  const [value, setValue] = useState<T>(initial)
  return { value, onChange: (e: FormEvent<HTMLInputElement | HTMLTextAreaElement>) => setValue(e.currentTarget.value as T), setValue }
}
