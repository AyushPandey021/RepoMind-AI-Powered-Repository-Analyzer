import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export type Theme = 'light' | 'dark'

interface ThemeState {
  theme: Theme
  toggle: () => void
}

function apply(theme: Theme) {
  document.documentElement.classList.toggle('dark', theme === 'dark')
}

export const useThemeStore = create<ThemeState>()(
  persist(
    (set, get) => ({
      theme: 'light',
      toggle: () => {
        const next: Theme = get().theme === 'dark' ? 'light' : 'dark'
        apply(next)
        set({ theme: next })
      },
    }),
    {
      name: 'repomind-theme',
      onRehydrateStorage: () => (state) => {
        // Re-apply the persisted theme once the store hydrates.
        if (state) apply(state.theme)
      },
    },
  ),
)

// Apply immediately on module load (before first React render).
apply(useThemeStore.getState().theme)
