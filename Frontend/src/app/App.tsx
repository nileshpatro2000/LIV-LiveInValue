import { Box, CircularProgress } from '@mui/material'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { usePageViewTracking } from '../api/usePageViewTracking'
import { useAuth } from '../auth/AuthProvider'
import { ProtectedRoute } from '../auth/ProtectedRoute'
import { RoleRoute } from '../auth/RoleRoute'
import { getRoleHomePath } from '../auth/roleNavigation'
import { AuthPage } from '../features/auth/AuthPage'
import { CreatePropertyPage } from '../features/dashboard/CreatePropertyPage'
import { RoleDashboardPage } from '../features/dashboard/RoleDashboardPage'
import { OwnerPropertiesPage } from '../features/dashboard/OwnerPropertiesPage'
import { OwnerBookingRequestsPage, TenantBookingStatusPage } from '../features/bookings/BookingPages'
import { ComplaintsPage } from '../features/complaints/ComplaintsPage'
import { PropertyDetailPage } from '../features/discovery/PropertyDetailPage'
import { PropertySearchPage } from '../features/discovery/PropertySearchPage'
import { RoomDetailPage } from '../features/discovery/RoomDetailPage'
import { MatchingPage, PropertyComparisonPage } from '../features/matching'
import { OwnerPropertyRoomsPage } from '../features/owner-rooms'
import {
  AdminAnalyticsPage,
  AdminComplaintsPage,
  AdminDashboardPage,
  AdminPropertiesPage,
  AdminUsersPage,
} from '../features/admin/AdminPages'
import { OwnerInsightsPage } from '../features/owner/OwnerInsightsPage'

function HomeRedirect() {
  const { user } = useAuth()
  return <Navigate to={user ? getRoleHomePath(user.role) : '/register'} replace />
}

function AppRoutes() {
  const { isInitializing } = useAuth()
  usePageViewTracking(undefined, !isInitializing)

  if (isInitializing) {
    return (
      <Box className="app-loading" role="status" aria-label="Checking your session">
        <CircularProgress size={28} />
      </Box>
    )
  }

  return (
    <Routes>
      <Route path="/" element={<HomeRedirect />} />
      <Route path="/register" element={<AuthPage key="register" mode="register" />} />
      <Route path="/login" element={<AuthPage key="login" mode="login" />} />
      <Route path="/properties" element={<PropertySearchPage />} />
      <Route path="/properties/:propertyId/rooms/:roomId" element={<RoomDetailPage />} />
      <Route path="/properties/:propertyId" element={<PropertyDetailPage />} />
      <Route element={<ProtectedRoute />}>
        <Route path="/welcome" element={<HomeRedirect />} />
        <Route element={<RoleRoute allowedRoles={['TENANT']} />}>
          <Route path="/tenant/dashboard" element={<RoleDashboardPage role="TENANT" />} />
          <Route path="/tenant/bookings" element={<TenantBookingStatusPage />} />
          <Route path="/tenant/complaints" element={<ComplaintsPage role="TENANT" />} />
          <Route path="/tenant/matches" element={<MatchingPage />} />
          <Route path="/tenant/matches/compare" element={<PropertyComparisonPage />} />
        </Route>
        <Route element={<RoleRoute allowedRoles={['OWNER']} />}>
          <Route path="/owner/dashboard" element={<RoleDashboardPage role="OWNER" />} />
          <Route path="/owner/insights" element={<OwnerInsightsPage />} />
          <Route path="/owner/properties" element={<OwnerPropertiesPage />} />
          <Route path="/owner/properties/new" element={<CreatePropertyPage />} />
          <Route path="/owner/properties/:propertyId/rooms" element={<OwnerPropertyRoomsPage />} />
          <Route path="/owner/bookings" element={<OwnerBookingRequestsPage />} />
          <Route path="/owner/complaints" element={<ComplaintsPage role="OWNER" />} />
        </Route>
        <Route element={<RoleRoute allowedRoles={['ADMIN']} />}>
          <Route path="/admin/dashboard" element={<AdminDashboardPage />} />
          <Route path="/admin/users" element={<AdminUsersPage />} />
          <Route path="/admin/properties" element={<AdminPropertiesPage />} />
          <Route path="/admin/complaints" element={<AdminComplaintsPage />} />
          <Route path="/admin/analytics" element={<AdminAnalyticsPage />} />
        </Route>
      </Route>
      <Route path="*" element={<HomeRedirect />} />
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  )
}
