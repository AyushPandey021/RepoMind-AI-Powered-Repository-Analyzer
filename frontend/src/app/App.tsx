import React from 'react'
import { createBrowserRouter, Navigate } from 'react-router-dom'
import Layout from '../components/Layout'
import AuthPage from '../features/AuthPage'
import Dashboard from '../features/Dashboard'
import RepoDetail from '../features/RepoDetail'
import { Overview, FileExplorer, CodeIntelligence } from '../features/Intelligence'
import { ArchitectureView, ImpactView } from '../features/ArchitectureView'
import { AssistantView } from '../features/AssistantView'
import { TestsView } from '../features/TestsView'
import { DocsView } from '../features/DocsView'
import { SettingsPage } from '../features/SettingsPage'
import { useAuthStore } from '../stores/authStore'

function RequireAuth({ children }: { children: React.ReactNode }) {
  const accessToken = useAuthStore((s) => s.accessToken)
  if (!accessToken) return <Navigate to="/login" replace />
  return <>{children}</>
}

export const router = createBrowserRouter([
  { path: '/login', element: <AuthPage mode="login" /> },
  { path: '/register', element: <AuthPage mode="register" /> },
  {
    path: '/',
    element: (
      <RequireAuth>
        <Layout />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <Dashboard /> },
      {
        path: 'repos/:repoId',
        element: <RepoDetail />,
        children: [
          { index: true, element: <Overview /> },
          { path: 'files', element: <FileExplorer /> },
          { path: 'intelligence', element: <CodeIntelligence /> },
          { path: 'architecture', element: <ArchitectureView /> },
          { path: 'assistant', element: <AssistantView /> },
          { path: 'tests', element: <TestsView /> },
          { path: 'docs', element: <DocsView /> },
          { path: 'impact', element: <ImpactView /> },
        ],
      },
      { path: 'settings', element: <SettingsPage /> },
    ],
  },
  { path: '*', element: <Navigate to="/" replace /> },
])
