import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'

import { googleMode, MemberContext, sessionClient, useSession, type Member } from '@/api/session'
import { AppLayout } from '@/components/AppLayout'
import { OverviewPage } from '@/pages/OverviewPage'
import { PlaygroundPage } from '@/pages/PlaygroundPage'
import { PoliciesPage } from '@/pages/PoliciesPage'
import { QuickstartPage } from '@/pages/QuickstartPage'
import { RequestsPage } from '@/pages/RequestsPage'
import { SignInPage } from '@/pages/SignInPage'

function Workspace({ member }: { member: Member | null }) {
  const [cache] = useState(() => new QueryClient({
    defaultOptions: { queries: { staleTime: 10_000, refetchOnWindowFocus: false } },
  }))
  useEffect(() => () => cache.clear(), [cache])
  return (
    <MemberContext.Provider value={member}>
      <QueryClientProvider client={cache}>
        <AppLayout />
      </QueryClientProvider>
    </MemberContext.Provider>
  )
}

function ProtectedConsole() {
  const { pathname, search } = useLocation()
  const { data, isPending, isError, refetch, expired } = useSession()
  useEffect(() => {
    if (!data) return
    const deadline = Math.min(Date.parse(data.idle_expires_at), Date.parse(data.absolute_expires_at))
    const timer = window.setTimeout(() => void refetch(), Math.max(1000, deadline - Date.now() + 500))
    return () => window.clearTimeout(timer)
  }, [data, refetch])
  if (!googleMode) return pathname === '/sign-in' ? <SignInPage /> : <Workspace member={null} />
  if (isPending) return <SignInPage loading />
  if (isError) return <SignInPage message="Could not check your session. Check the backend connection and try again."
    retry={() => void refetch()} />
  if (!data) {
    if (pathname !== '/sign-in') return <Navigate to={expired ? '/sign-in?error=expired' : '/sign-in'} replace />
    const error = new URLSearchParams(search).get('error')
    return <SignInPage message={error === 'oauth' ? 'Google sign-in was cancelled or could not be completed. Try again.'
      : error === 'expired' ? 'Your session expired. Sign in again.' : undefined} />
  }
  if (pathname === '/sign-in' || pathname === '/') return <Navigate to="/overview" replace />
  return <Workspace key={[data.user_id, data.workspace_id, data.role].join(':')} member={data} />
}

export function App() {
  return (
    <QueryClientProvider client={sessionClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<ProtectedConsole />}>
            <Route index element={<OverviewPage />} />
            <Route path="/overview" element={<OverviewPage />} />
            <Route path="/sign-in" element={<SignInPage />} />
            <Route path="/requests" element={<RequestsPage />} />
            <Route path="/requests/:requestId" element={<RequestsPage />} />
            <Route path="/policies" element={<PoliciesPage />} />
            <Route path="/playground" element={<PlaygroundPage />} />
            <Route path="/quickstart" element={<QuickstartPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
