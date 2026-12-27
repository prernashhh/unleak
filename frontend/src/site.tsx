import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { LandingPage, PublicQuickstart } from './pages/LandingPage'
import { PublicDemoPage } from './pages/PublicDemoPage'
import './index.css'

// No console router, session bootstrap or workspace cache in this build.
createRoot(document.getElementById('root')!).render(
  <BrowserRouter>
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/welcome" element={<LandingPage />} />
      <Route path="/quickstart" element={<><title>Unleak | Quickstart</title><PublicQuickstart /></>} />
      <Route path="/demo" element={<PublicDemoPage />} />
    </Routes>
  </BrowserRouter>,
)
