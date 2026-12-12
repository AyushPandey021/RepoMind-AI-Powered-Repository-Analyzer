import { type FormEvent, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { authApi } from '../api/endpoints'
import { Button, ErrorBanner, Input } from '../components/ui'
import { useAuthStore } from '../stores/authStore'

export default function AuthPage({ mode }: { mode: 'login' | 'register' }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const setAuth = useAuthStore((s) => s.setAuth)
  const navigate = useNavigate()

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      const tokens =
        mode === 'login'
          ? await authApi.login(email, password)
          : await authApi.register(email, password)
      setAuth(tokens)
      navigate('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex h-screen items-center justify-center bg-surface">
      <div className="w-96">
        <h1 className="mb-1 text-center text-2xl font-bold text-white">RepoMind</h1>
        <p className="mb-8 text-center text-sm text-slate-500">
          {mode === 'login' ? 'Sign in to your workspace' : 'Create your workspace account'}
        </p>
        <form onSubmit={submit} className="space-y-4 rounded-lg border border-surface-border bg-surface-raised p-6">
          {error && <ErrorBanner message={error} />}
          <Input
            type="email" placeholder="Email" value={email} required
            onChange={(e) => setEmail(e.target.value)} autoComplete="email"
          />
          <Input
            type="password" placeholder="Password (min 8 characters)" value={password} required
            minLength={8} onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
          />
          <Button type="submit" disabled={busy} className="w-full">
            {busy ? 'Working...' : mode === 'login' ? 'Sign in' : 'Create account'}
          </Button>
          <p className="text-center text-xs text-slate-500">
            {mode === 'login' ? (
              <>No account yet? <a className="text-accent hover:underline" href="/register">Register</a></>
            ) : (
              <>Already registered? <a className="text-accent hover:underline" href="/login">Sign in</a></>
            )}
          </p>
        </form>
      </div>
    </div>
  )
}
