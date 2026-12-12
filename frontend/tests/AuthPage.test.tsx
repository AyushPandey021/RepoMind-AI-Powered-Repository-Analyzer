import { describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import AuthPage from '../src/features/AuthPage'
import { useAuthStore } from '../src/stores/authStore'

// The API layer talks to the backend over fetch; tests stub the auth endpoints.
vi.stubGlobal(
  'fetch',
  vi.fn((_input: RequestInfo | URL) =>
    Promise.resolve(
      new Response(
        JSON.stringify({
          access_token: 'test-token',
          refresh_token: 'test-refresh',
          user: { id: 'u1', email: 'a@b.c', role: 'user' },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    ),
  ),
)

function renderWithProviders(ui: React.ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('AuthPage', () => {
  it('renders the login form', () => {
    renderWithProviders(<AuthPage mode="login" />)
    expect(screen.getByPlaceholderText('Email')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument()
  })

  it('stores tokens on successful login', async () => {
    renderWithProviders(<AuthPage mode="login" />)
    await userEvent.type(screen.getByPlaceholderText('Email'), 'a@b.c')
    await userEvent.type(screen.getByPlaceholderText(/Password/), 'password123')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => expect(useAuthStore.getState().accessToken).toBe('test-token'))
  })
})
