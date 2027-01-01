import { Toaster } from 'sonner'
import { QueryClientProvider } from '@tanstack/react-query'
import { createBrowserRouter, Navigate, RouterProvider } from 'react-router-dom'

import { TooltipProvider } from '@/components/ui/tooltip'

import { AppShell } from '@/components/app-shell'
import { ProtectedRoute } from '@/components/protected-route'
import { AuthProvider } from '@/contexts/auth-context'
import { queryClient } from '@/lib/query-client'
import { AIToolboxPage } from '@/pages/ai-toolbox-page'
import { AssetsPage } from '@/pages/assets-page'
import { AssetsCharactersPanel } from '@/pages/assets/characters-panel'
import { AssetsGraphPanel } from '@/pages/assets/graph-entities-panel'
import { AssetsPortraitsPanel } from '@/pages/assets/portraits-panel'
import { AssetsStoriesPanel } from '@/pages/assets/stories-panel'
import { CharactersPage } from '@/pages/characters-page'
import { DashboardPage } from '@/pages/dashboard-page'
import { HomePage } from '@/pages/home-page'
import { LoginPage } from '@/pages/login-page'
import { ProjectEditorPage } from '@/pages/project-editor-page'
import { ProjectAIWorkspacePage } from '@/pages/project-ai-workspace-page'
import { ProjectSettingsPage } from '@/pages/project-settings-page'
import { ProjectWorldPage } from '@/pages/project-world-page'
import { ProjectGraphPage } from '@/pages/project-graph-page'
import { ProjectWorkspacePage } from '@/pages/project-workspace-page'
import { RegisterPage } from '@/pages/register-page'
import { ReaderPage } from '@/pages/reader-page'
import { SettingsPage } from '@/pages/settings-page'

const router = createBrowserRouter([
  {
    path: '/',
    element: <HomePage />,
  },
  {
    path: '/login',
    element: <LoginPage />,
  },
  {
    path: '/register',
    element: <RegisterPage />,
  },
  {
    path: '/projects/:projectId/read',
    element: <ProtectedRoute><ReaderPage /></ProtectedRoute>,
  },
  {
    path: '/',
    element: (
      <ProtectedRoute>
        <AppShell />
      </ProtectedRoute>
    ),
    children: [
      {
        path: 'workspace',
        element: <DashboardPage />,
      },
      {
        path: 'characters',
        element: <Navigate to="/assets/characters" replace />,
      },
      {
        path: 'assets',
        element: <AssetsPage />,
        children: [
          { index: true, element: <Navigate to="characters" replace /> },
          { path: 'characters', element: <AssetsCharactersPanel /> },
          { path: 'stories', element: <AssetsStoriesPanel /> },
          { path: 'graph-entities', element: <AssetsGraphPanel /> },
          { path: 'portraits', element: <AssetsPortraitsPanel /> },
        ],
      },
      {
        path: 'projects/:projectId',
        element: <ProjectWorkspacePage />,
      },
      {
        path: 'projects/:projectId/settings',
        element: <ProjectSettingsPage />,
      },
      {
        path: 'projects/:projectId/characters',
        element: <CharactersPage />,
      },
      {
        path: 'projects/:projectId/editor/:chapterId',
        element: <ProjectEditorPage />,
      },
      {
        path: 'projects/:projectId/world',
        element: <ProjectWorldPage />,
      },
      {
        path: 'projects/:projectId/graph',
        element: <ProjectGraphPage />,
      },
      {
        path: 'projects/:projectId/ai-workspace',
        element: <ProjectAIWorkspacePage />,
      },
      {
        path: 'ai-toolbox',
        element: <AIToolboxPage />,
      },
      {
        path: 'settings',
        element: <SettingsPage />,
      },
    ],
  },
  {
    path: '*',
    element: <Navigate to="/" replace />,
  },
])

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <TooltipProvider>
          <RouterProvider router={router} />
          <Toaster richColors position="top-right" theme="dark" />
        </TooltipProvider>
      </AuthProvider>
    </QueryClientProvider>
  )
}

export default App
