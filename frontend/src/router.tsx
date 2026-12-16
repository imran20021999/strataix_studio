import { lazy, Suspense } from 'react'
import { createBrowserRouter, Navigate } from 'react-router-dom'
import { useAuth } from './auth/AuthContext'
import { PublicOnly, RequireAuth, RequireOwner, Splash } from './auth/guards'
import InvitePage from './pages/InvitePage'
import LandingPage from './pages/LandingPage'
import LoginPage from './pages/LoginPage'
import NotFoundPage from './pages/NotFoundPage'
import SignupPage from './pages/SignupPage'
import AgentEditorPage from './pages/studio/AgentEditorPage'
import AgentsPage from './pages/studio/AgentsPage'
import ConnectionsPage from './pages/studio/ConnectionsPage'
import MembersPage from './pages/studio/MembersPage'
import OverviewPage from './pages/studio/OverviewPage'
import SettingsPage from './pages/studio/SettingsPage'
import StudioLayout from './pages/studio/StudioLayout'
import ToolEditorPage from './pages/studio/ToolEditorPage'
import ToolsPage from './pages/studio/ToolsPage'
import WorkflowsPage from './pages/studio/WorkflowsPage'

// React Flow is heavy; keep it out of the initial bundle.
const WorkflowEditorPage = lazy(() => import('./pages/studio/WorkflowEditorPage'))

export function RootPage() {
  const { user, loading } = useAuth()
  if (loading) return <Splash />
  if (user) return <Navigate to="/studio" replace />
  return <LandingPage />
}

export const router = createBrowserRouter([
  { path: '/', element: <RootPage /> },
  {
    element: <PublicOnly />,
    children: [
      { path: '/login', element: <LoginPage /> },
      { path: '/signup', element: <SignupPage /> },
    ],
  },
  { path: '/invite/:token', element: <InvitePage /> },
  {
    element: <RequireAuth />,
    children: [
      {
        path: '/studio',
        element: <StudioLayout />,
        children: [
          { index: true, element: <OverviewPage /> },
          { path: 'agents', element: <AgentsPage /> },
          { path: 'agents/:id', element: <AgentEditorPage /> },
          { path: 'tools', element: <ToolsPage /> },
          { path: 'tools/:id', element: <ToolEditorPage /> },
          { path: 'connections', element: <ConnectionsPage /> },
          { path: 'settings', element: <SettingsPage /> },
          {
            element: <RequireOwner />,
            children: [{ path: 'members', element: <MembersPage /> }],
          },
          { path: 'workflows', element: <WorkflowsPage /> },
          {
            path: 'workflows/:id',
            element: (
              <Suspense fallback={<Splash />}>
                <WorkflowEditorPage />
              </Suspense>
            ),
          },
        ],
      },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
])
