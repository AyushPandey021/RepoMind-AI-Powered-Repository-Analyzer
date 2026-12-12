import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuthStore } from '../stores/authStore'
import { useThemeStore } from '../stores/themeStore'

const NAV_ITEMS = [
  { to: '/', label: 'Repositories', icon: 'M3 7v10h18V7H3zm0-2h18M7 21h10' },
  { to: '/settings', label: 'AI Providers', icon: 'M12 8a4 4 0 100 8 4 4 0 000-8z' },
]

function ThemeToggle() {
  const theme = useThemeStore((s) => s.theme)
  const toggle = useThemeStore((s) => s.toggle)
  return (
    <button
      onClick={toggle}
      title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
      className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-sm text-muted hover:bg-surface hover:text-content"
    >
      {theme === 'dark' ? (
        <>
          <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round"
              d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.36 6.36l-.7-.7M6.34 6.34l-.7-.7m12.72 0l-.7.7M6.34 17.66l-.7.7M16 12a4 4 0 11-8 0 4 4 0 018 0z" />
          </svg>
          Light mode
        </>
      ) : (
        <>
          <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round"
              d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z" />
          </svg>
          Dark mode
        </>
      )}
    </button>
  )
}

export default function Layout() {
  const user = useAuthStore((s) => s.user)
  const logout = useAuthStore((s) => s.logout)
  const navigate = useNavigate()

  return (
    <div className="flex h-screen bg-surface text-content">
      <aside className="flex w-56 flex-col border-r border-surface-border bg-surface-raised">
        <div className="flex items-center gap-2 px-5 py-5">
          <span className="text-lg font-bold tracking-tight text-content">RepoMind</span>
        </div>
        <nav className="flex-1 space-y-1 px-3">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `block rounded-md px-3 py-2 text-sm ${
                  isActive ? 'bg-accent/15 text-accent' : 'text-muted hover:bg-surface hover:text-content'
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="space-y-1 border-t border-surface-border p-4">
          <ThemeToggle />
          {user && (
            <>
              <p className="truncate px-3 pt-2 text-sm text-muted">{user.email}</p>
              <button
                onClick={() => { logout(); navigate('/login') }}
                className="px-3 text-xs text-faint hover:text-content"
              >
                Sign out
              </button>
            </>
          )}
        </div>
      </aside>
      <main className="flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  )
}
