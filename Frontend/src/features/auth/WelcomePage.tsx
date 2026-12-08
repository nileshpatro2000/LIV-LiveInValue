import { ArrowBackRounded, HomeRounded, LogoutRounded } from '@mui/icons-material'
import { Alert, Box, Button, CircularProgress } from '@mui/material'
import { useState } from 'react'
import { Link as RouterLink, Navigate, useNavigate } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/errorMapper'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'

export function WelcomePage() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  if (!user) {
    return <Navigate to="/login" replace />
  }

  if (user.role !== 'ADMIN') {
    return <Navigate to={getRoleHomePath(user.role)} replace />
  }

  const handleLogout = async () => {
    setError(null)
    setIsSubmitting(true)
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch (logoutError) {
      setError(getApiErrorMessage(logoutError, 'We could not complete sign out. Please try again.'))
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <main className="welcome-screen">
      <header className="site-header">
        <RouterLink className="brand" to="/register">
          <span className="brand-mark"><HomeRounded fontSize="small" /></span>
          <span>LIV</span>
        </RouterLink>
        <Button
          disabled={isSubmitting}
          onClick={handleLogout}
          startIcon={isSubmitting ? <CircularProgress size={16} /> : <LogoutRounded />}
          variant="text"
        >
          Sign out
        </Button>
      </header>
      <Box className="welcome-card">
        {error && <Alert severity="error">{error}</Alert>}
        <div className="confirmation-icon"><HomeRounded /></div>
        <span className="form-kicker">You're all set</span>
        <h1>Welcome, {user.full_name.split(' ')[0]}.</h1>
        <p>
          Your {user.role.toLowerCase()} account is ready. Your LIV workspace is coming next.
        </p>
        <Button
          component={RouterLink}
          startIcon={<ArrowBackRounded />}
          to="/register"
          variant="outlined"
        >
          Back to LIV
        </Button>
      </Box>
      <footer className="page-footer">
        <span>© {new Date().getFullYear()} LIV</span>
        <span>From finding a room to improving the stay.</span>
      </footer>
    </main>
  )
}
