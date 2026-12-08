import { ApartmentRounded, CalendarMonthRounded, HomeRounded, InsightsRounded, LogoutRounded, MeetingRoomRounded, SupportAgentRounded, TuneRounded } from '@mui/icons-material'
import { Alert, Button, Chip, CircularProgress } from '@mui/material'
import { useState, type ReactNode } from 'react'
import { Link as RouterLink, Navigate, useNavigate } from 'react-router-dom'
import type { To } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/errorMapper'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import './dashboard.css'

interface RoleDashboardPageProps {
  role: 'TENANT' | 'OWNER'
}

interface DashboardFeature {
  icon: ReactNode
  title: string
  description: string
  status: string
  to?: To
  actionLabel?: string
}

interface DashboardContent {
  roleLabel: string
  heading: string
  description: string
  features: DashboardFeature[]
}

const dashboardContent: Record<'TENANT' | 'OWNER', DashboardContent> = {
  TENANT: {
    roleLabel: 'Tenant workspace',
    heading: 'Find a place that feels like yours.',
    description: 'Your space for discovering rooms, saving the right fit, and keeping track of your stay.',
    features: [
      { icon: <HomeRounded />, title: 'Find a room', description: 'Explore available rooms and compare the details that matter.', status: 'Available', to: '/properties', actionLabel: 'Browse rooms' },
      { icon: <TuneRounded />, title: 'Smart matching', description: 'Set your preferences and see why properties fit your needs.', status: 'Available', to: '/tenant/matches', actionLabel: 'Find my match' },
      { icon: <CalendarMonthRounded />, title: 'Your stays', description: 'Follow booking requests and stay updates in one place.', status: 'Available', to: '/tenant/bookings', actionLabel: 'View requests' },
      { icon: <SupportAgentRounded />, title: 'Support requests', description: 'Report an issue during your stay and follow its resolution.', status: 'Available', to: '/tenant/complaints', actionLabel: 'Get support' },
    ],
  },
  OWNER: {
    roleLabel: 'Owner workspace',
    heading: 'Make your property easy to call home.',
    description: 'Your space for managing listings, responding to requests, and looking after your residents.',
    features: [
      { icon: <ApartmentRounded />, title: 'Your properties', description: 'Review your listings, locations, and publication status.', status: 'Available', to: '/owner/properties', actionLabel: 'Manage properties' },
      { icon: <MeetingRoomRounded />, title: 'Booking requests', description: 'Review tenant requests and manage each stay.', status: 'Available', to: '/owner/bookings', actionLabel: 'Review requests' },
      { icon: <SupportAgentRounded />, title: 'Resident concerns', description: 'Respond to complaints and keep a clear status history.', status: 'Available', to: '/owner/complaints', actionLabel: 'View complaints' },
      { icon: <InsightsRounded />, title: 'Property insights', description: 'Track reviews, complaints, and property health.', status: 'Available', to: '/owner/insights', actionLabel: 'View insights' },
    ],
  },
}

export function RoleDashboardPage({ role }: RoleDashboardPageProps) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  const [isSigningOut, setIsSigningOut] = useState(false)

  if (!user) {
    return <Navigate to="/login" replace />
  }
  if (user.role !== role) {
    return <Navigate to={getRoleHomePath(user.role)} replace />
  }

  const content = dashboardContent[role]
  const firstName = user.full_name.trim().split(/\s+/)[0] || user.full_name

  const handleSignOut = async () => {
    setError(null)
    setIsSigningOut(true)
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch (logoutError) {
      setError(getApiErrorMessage(logoutError, 'We could not complete sign out. Please try again.'))
    } finally {
      setIsSigningOut(false)
    }
  }

  return (
    <main className="workspace-shell">
      <header className="workspace-header">
        <RouterLink className="brand" to={getRoleHomePath(role)}>
          <span className="brand-mark"><HomeRounded fontSize="small" /></span>
          <span>LIV</span>
        </RouterLink>
        <div className="workspace-account">
          <div className="account-copy">
            <strong>{user.full_name}</strong>
            <span>{user.email}</span>
          </div>
          <Button
            disabled={isSigningOut}
            onClick={handleSignOut}
            startIcon={isSigningOut ? <CircularProgress size={16} /> : <LogoutRounded />}
            variant="outlined"
          >
            Sign out
          </Button>
        </div>
      </header>

      <section className="workspace-hero" aria-labelledby="workspace-title">
        <div>
          <Chip className="workspace-role-chip" label={content.roleLabel} size="small" />
          <h1 id="workspace-title">Welcome, {firstName}.</h1>
          <h2>{content.heading}</h2>
          <p>{content.description}</p>
        </div>
        <div className="workspace-hero-art" aria-hidden="true">
          {role === 'TENANT' ? <HomeRounded /> : <ApartmentRounded />}
        </div>
      </section>

      {error && <Alert severity="error" role="alert">{error}</Alert>}

      <section className="workspace-section" aria-labelledby="workspace-features-title">
        <div className="workspace-section-heading">
          <div>
            <span className="workspace-kicker">YOUR LIV WORKSPACE</span>
            <h2 id="workspace-features-title">What you can do here</h2>
          </div>
          <span className="workspace-phase">
            {role === 'TENANT' ? 'Room discovery is available' : 'Property management is available'}
          </span>
        </div>
        <div className="workspace-feature-grid">
          {content.features.map((feature) => (
            <article className="workspace-feature-card" key={feature.title}>
              <span className="workspace-feature-icon">{feature.icon}</span>
              <div className="workspace-feature-copy">
                <h3>{feature.title}</h3>
                <p>{feature.description}</p>
              </div>
              {feature.to && feature.actionLabel ? (
                <Button component={RouterLink} size="small" to={feature.to} variant="text">
                  {feature.actionLabel}
                </Button>
              ) : (
                <Chip label={feature.status} size="small" variant="outlined" />
              )}
            </article>
          ))}
        </div>
      </section>

      <footer className="workspace-footer">
        <SupportAgentRounded fontSize="small" />
        <span>
          {role === 'TENANT'
            ? 'Browse available rooms to start exploring your next home.'
            : 'Manage your properties and rooms, then review tenant booking requests.'}
        </span>
      </footer>
    </main>
  )
}
