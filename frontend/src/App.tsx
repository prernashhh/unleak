import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'

import { googleMode, MemberContext, passwordAuth, sessionClient, useSession, type Member } from '@/api/session'
import { AppLayout } from '@/components/AppLayout'
import { ApiKeysPage } from '@/pages/ApiKeysPage'
import { OverviewPage } from '@/pages/OverviewPage'
import { PlaygroundPage } from '@/pages/PlaygroundPage'
import { PoliciesPage } from '@/pages/PoliciesPage'
import { QuickstartPage } from '@/pages/QuickstartPage'
import { RequestsPage } from '@/pages/RequestsPage'
import { CreateAccountPage } from '@/pages/CreateAccountPage'
import { SignInPage } from '@/pages/SignInPage'
import { VerifyEmailPage } from '@/pages/VerifyEmailPage'
import { LandingPage, PublicQuickstart } from '@/pages/LandingPage'
import { PublicDemoPage } from '@/pages/PublicDemoPage'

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
  // An emailed link opens whether or not this browser already has a session.
  if (passwordAuth && pathname === '/verify-email') return <VerifyEmailPage />
  if (isPending) return <SignInPage loading />
  if (isError) return <SignInPage message="Could not check your session. Check the backend connection and try again."
    retry={() => void refetch()} />
  if (!data) {
    if (passwordAuth && pathname === '/create-account') return <CreateAccountPage />
    if (pathname !== '/sign-in') return <Navigate to={expired ? '/sign-in?error=expired' : '/sign-in'} replace />
    const error = new URLSearchParams(search).get('error')
    return <SignInPage message={error === 'oauth' ? 'Google sign-in was cancelled or could not be completed. Try again.'
      : error === 'password_account' ? 'An account with this email already uses a password. Sign in with your password.'
      : error === 'expired' ? 'Your session expired. Sign in again.' : undefined} />
  }
  if (['/', '/sign-in', '/create-account'].includes(pathname)) return <Navigate to="/overview" replace />
  return <Workspace key={[data.user_id, data.workspace_id, data.role].join(':')} member={data} />
}

export function App() {
  return (
    <QueryClientProvider client={sessionClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/welcome" element={<LandingPage />} />
          <Route path="/demo" element={<PublicDemoPage />} />
          {googleMode && <Route path="/" element={<LandingPage />} />}
          {googleMode && <Route path="/quickstart" element={<PublicQuickstart />} />}
          <Route element={<ProtectedConsole />}>
            {!googleMode && <Route index element={<OverviewPage />} />}
            <Route path="/overview" element={<OverviewPage />} />
            <Route path="/sign-in" element={<SignInPage />} />
            <Route path="/create-account" element={<CreateAccountPage />} />
            <Route path="/verify-email" element={<VerifyEmailPage />} />
            <Route path="/requests" element={<RequestsPage />} />
            <Route path="/requests/:requestId" element={<RequestsPage />} />
            <Route path="/policies" element={<PoliciesPage />} />
            <Route path="/playground" element={<PlaygroundPage />} />
            {!googleMode && <Route path="/quickstart" element={<QuickstartPage />} />}
            <Route path="/api-keys" element={<ApiKeysPage />} />
            <Route path="*" element={<Navigate to={googleMode ? '/overview' : '/'} replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
