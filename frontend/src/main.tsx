import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { AuthProvider } from './auth/AuthContext'
import './styles/tokens.css'
import './styles/login.css'
import './styles/auth-intro.css'
import './styles/studio.css'
import './styles/landing.css'
import './styles/landing-motion.css'
import './styles/landing-motion2.css'
import './styles/landing-canvas.css'
import './styles/landing-ref.css'
import './styles/landing-intro.css'

const container = document.getElementById('root')
if (!container) throw new Error('Root element not found')

createRoot(container).render(
  <StrictMode>
    <AuthProvider>
      <App />
    </AuthProvider>
  </StrictMode>,
)
