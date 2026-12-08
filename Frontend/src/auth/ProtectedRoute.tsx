import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from './AuthProvider'

export function ProtectedRoute() {
  const { user, isInitializing } = useAuth()
  if (isInitializing) {
    return null
  }
  return user ? <Outlet /> : <Navigate to="/login" replace />
}
