import { useEffect, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuthStore } from '../stores/authStore'
import { useThemeStore } from '../stores/themeStore'
import { Toaster } from './ui'

const icon = {
  width: 18,
  height: 18,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 2,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
  'aria-hidden': true,
}

const NAV_ITEMS = [
  {
    to: '/',
    label: 'Repositories',
    icon: (
      <svg {...icon}>
        <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
        <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
      </svg>
    ),
  },
  {
    to: '/settings',
    label: 'AI Providers',
    icon: (
      <svg {...icon}>
        <circle cx="12" cy="12" r="3" />
        <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
      </svg>
    ),
  },
]

function ThemeToggle({ collapsed }: { collapsed: boolean }) {
  const theme = useThemeStore((s) => s.theme)
  const toggle = useThemeStore((s) => s.toggle)
  return (
    <button
      onClick={toggle}
      title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
      className={`flex items-center gap-2.5 rounded-md text-sm text-muted transition-colors hover:bg-surface hover:text-content ${
        collapsed ? 'justify-center px-2 py-2' : 'px-3 py-2'
      }`}
    >
      {theme === 'dark' ? (
        <svg {...icon} className="h-4 w-4 shrink-0">
          <circle cx="12" cy="12" r="4" />
          <path d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.36 6.36l-.7-.7M6.34 6.34l-.7-.7m12.72 0l-.7.7M6.34 17.66l-.7.7M16 12a4 4 0 11-8 0 4 4 0 018 0z" />
        </svg>
      ) : (
        <svg {...icon} className="h-4 w-4 shrink-0">
          <path d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z" />
        </svg>
      )}
      {!collapsed && <span>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</span>}
    </button>
  )
}

function SidebarContent({
  collapsed, onToggleCollapse, onNavigate,
}: { collapsed: boolean; onToggleCollapse?: () => void; onNavigate?: () => void }) {
  const user = useAuthStore((s) => s.user)
  const logout = useAuthStore((s) => s.logout)
  const navigate = useNavigate()

  return (
    <div className="flex h-full flex-col">
      {/* Brand */}
      <div className={`flex items-center gap-2.5 px-4 py-5 ${collapsed ? 'justify-center px-2' : ''}`}>
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent text-sm font-bold text-white">
          R
        </span>
        {!collapsed && (
          <span className="text-lg font-bold tracking-tight text-content">RepoMind</span>
        )}
      </div>

      {/* Navigation */}
      <nav className={`flex-1 space-y-1 ${collapsed ? 'px-2' : 'px-3'}`}>
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === '/'}
            onClick={onNavigate}
            title={collapsed ? item.label : undefined}
            className={({ isActive }) =>
              `relative flex items-center gap-2.5 rounded-md text-sm transition-colors ${
                collapsed ? 'justify-center px-2 py-2' : 'px-3 py-2'
              } ${isActive ? 'bg-accent/10 font-medium text-accent' : 'text-muted hover:bg-surface hover:text-content'}`
            }
          >
            {({ isActive }) => (
              <>
                {isActive && (
                  <span className="absolute left-0 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full bg-accent" />
                )}
                {item.icon}
                {!collapsed && <span>{item.label}</span>}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      {/* Bottom section */}
      <div className={`space-y-1 border-t border-surface-border p-3 ${collapsed ? 'px-2' : ''}`}>
        <ThemeToggle collapsed={collapsed} />
        {user && (
          <div className={`flex items-center gap-2.5 pt-2 ${collapsed ? 'justify-center' : 'px-1'}`}>
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent/10 text-xs font-semibold text-accent">
              {user.email[0].toUpperCase()}
            </span>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-medium text-content">{user.email}</p>
                <button
                  onClick={() => {
                    logout()
                    navigate('/login')
                  }}
                  className="text-[11px] text-faint transition-colors hover:text-content"
                >
                  Sign out
                </button>
              </div>
            )}
          </div>
        )}
        {onToggleCollapse && (
          <button
            onClick={onToggleCollapse}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className={`hidden w-full items-center gap-2.5 rounded-md text-sm text-muted transition-colors hover:bg-surface hover:text-content md:flex ${
              collapsed ? 'justify-center px-2 py-2' : 'px-3 py-2'
            }`}
          >
            <svg {...icon} className="h-4 w-4 shrink-0">
              {collapsed ? <path d="M9 18l6-6-6-6" /> : <path d="M15 18l-6-6 6-6" />}
            </svg>
            {!collapsed && <span>Collapse</span>}
          </button>
        )}
      </div>
    </div>
  )
}

const COLLAPSE_KEY = 'repomind-sidebar-collapsed'

export default function Layout() {
  const [collapsed, setCollapsed] = useState(
    () => localStorage.getItem(COLLAPSE_KEY) === '1',
  )
  const [mobileOpen, setMobileOpen] = useState(false)

  useEffect(() => {
    localStorage.setItem(COLLAPSE_KEY, collapsed ? '1' : '0')
  }, [collapsed])

  return (
    <div className="flex h-screen bg-surface text-content">
      {/* Desktop sidebar */}
      <aside
        className={`hidden shrink-0 border-r border-surface-border bg-surface-raised transition-[width] motion-safe:duration-200 md:block ${
          collapsed ? 'w-16' : 'w-60'
        }`}
      >
        <SidebarContent
          collapsed={collapsed}
          onToggleCollapse={() => setCollapsed((c) => !c)}
        />
      </aside>

      {/* Mobile sidebar overlay */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 md:hidden" role="dialog" aria-modal="true">
          <div
            className="absolute inset-0 bg-black/50"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="absolute left-0 top-0 h-full w-60 border-r border-surface-border bg-surface-raised shadow-xl">
            <SidebarContent collapsed={false} onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}

      {/* Main column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile top bar */}
        <div className="flex items-center gap-3 border-b border-surface-border bg-surface-raised px-4 py-3 md:hidden">
          <button
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
            className="rounded-md p-1.5 text-muted hover:bg-surface hover:text-content"
          >
            <svg {...icon} className="h-5 w-5">
              <path d="M3 6h18M3 12h18M3 18h18" />
            </svg>
          </button>
          <span className="text-base font-bold tracking-tight text-content">RepoMind</span>
        </div>

        <main className="min-w-0 flex-1 overflow-y-auto">
          <div className="view-enter min-h-full">
            <Outlet />
          </div>
          <Toaster />
        </main>
      </div>
    </div>
  )
}
