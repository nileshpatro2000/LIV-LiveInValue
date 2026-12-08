import { Navigate, Outlet } from 'react-router-dom'
import type { UserRole } from '../api/types'
import { useAuth } from './AuthProvider'
import { getRoleHomePath } from './roleNavigation'

interface RoleRouteProps {
  allowedRoles: UserRole[]
}

export function RoleRoute({ allowedRoles }: RoleRouteProps) {
  const { user } = useAuth()
  return user && allowedRoles.includes(user.role)
    ? <Outlet />
    : <Navigate to={user ? getRoleHomePath(user.role) : '/login'} replace />
}
