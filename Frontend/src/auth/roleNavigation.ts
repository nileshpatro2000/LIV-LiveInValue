import type { UserRole } from '../api/types'

export function getRoleHomePath(role: UserRole): string {
  switch (role) {
    case 'TENANT':
      return '/tenant/dashboard'
    case 'OWNER':
      return '/owner/dashboard'
    case 'ADMIN':
      return '/admin/dashboard'
  }
}
