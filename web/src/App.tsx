import { AuthProvider } from './auth/AuthContext'
import LoginPage from './pages/LoginPage'
import './App.css'

export default function App() {
  return (
    <AuthProvider>
      <LoginPage />
    </AuthProvider>
  )
}
