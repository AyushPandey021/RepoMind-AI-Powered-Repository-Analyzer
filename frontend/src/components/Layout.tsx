import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuthStore } from '../stores/authStore'

const NAV_ITEMS = [
  { to: '/', label: 'Repositories', icon: 'M3 7v10h18V7H3zm0-2h18M7 21h10' },
  { to: '/settings', label: 'AI Providers', icon: 'M12 8a4 4 0 100 8 4 4 0 000-8z' },
]

export default function Layout() {
  const user = useAuthStore((s) => s.user)
  const logout = useAuthStore((s) => s.logout)
  const navigate = useNavigate()

  return (
    <div className="flex h-screen bg-surface text-slate-200">
      <aside className="flex w-56 flex-col border-r border-surface-border bg-surface-raised">
        <div className="flex items-center gap-2 px-5 py-5">
          <span className="text-lg font-bold tracking-tight text-white">RepoMind</span>
        </div>
        <nav className="flex-1 space-y-1 px-3">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `block rounded-md px-3 py-2 text-sm ${
                  isActive ? 'bg-accent/15 text-accent' : 'text-slate-400 hover:bg-surface hover:text-slate-200'
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        {user && (
          <div className="border-t border-surface-border p-4">
            <p className="truncate text-sm text-slate-300">{user.email}</p>
            <button
              onClick={() => { logout(); navigate('/login') }}
              className="mt-2 text-xs text-slate-500 hover:text-slate-300"
            >
              Sign out
            </button>
          </div>
        )}
      </aside>
      <main className="flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  )
}
