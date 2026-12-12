import { create } from 'zustand'

export type ToastKind = 'success' | 'error' | 'info'

export interface Toast {
  id: number
  kind: ToastKind
  message: string
}

interface ToastState {
  toasts: Toast[]
  push: (message: string, kind?: ToastKind) => void
  dismiss: (id: number) => void
}

let nextId = 1

export const useToastStore = create<ToastState>()((set, get) => ({
  toasts: [],
  push: (message, kind = 'info') => {
    const id = nextId++
    set({ toasts: [...get().toasts, { id, kind, message }] })
    // auto-dismiss after 3.5s (errors stay a bit longer)
    window.setTimeout(() => get().dismiss(id), kind === 'error' ? 6000 : 3500)
  },
  dismiss: (id) => set({ toasts: get().toasts.filter((t) => t.id !== id) }),
}))

/** Convenience helper usable outside React components. */
export const toast = (message: string, kind: ToastKind = 'info') =>
  useToastStore.getState().push(message, kind)
