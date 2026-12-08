import { ArrowForward, CheckCircleOutlined, HomeRounded, ShieldOutlined } from '@mui/icons-material'
import { Alert, Button, Chip, Link as MuiLink } from '@mui/material'
import { useState } from 'react'
import { Link as RouterLink, useNavigate } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/errorMapper'
import type { LoginRequest, RegisterRequest } from '../../api/types'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import { SignInForm } from './SignInForm'
import { SignUpForm } from './SignUpForm'
import type { SignInValues, SignUpValues } from './authSchemas'
import './auth.css'

const currentYear = new Date().getFullYear()

interface AuthPageProps {
  mode: 'login' | 'register'
}

export function AuthPage({ mode }: AuthPageProps) {
  const isRegister = mode === 'register'
  const navigate = useNavigate()
  const { bootstrapError, login, register } = useAuth()
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [confirmationEmail, setConfirmationEmail] = useState<string | null>(null)

  const handleLogin = async (values: SignInValues) => {
    setError(null)
    setIsSubmitting(true)
    try {
      const payload: LoginRequest = values
      const user = await login(payload)
      navigate(getRoleHomePath(user.role), { replace: true })
    } catch (submitError) {
      setError(getApiErrorMessage(submitError, 'We could not sign you in. Please try again.'))
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleRegister = async (values: SignUpValues) => {
    setError(null)
    setConfirmationEmail(null)
    setIsSubmitting(true)
    try {
      const payload: RegisterRequest = {
        email: values.email,
        password: values.password,
        full_name: values.full_name.trim(),
        requested_role: values.requested_role,
        ...(values.phone.trim() ? { phone: values.phone.trim() } : {}),
      }
      const result = await register(payload)
      if (result.email_confirmation_required) {
        setConfirmationEmail(result.user.email)
      } else {
        navigate(getRoleHomePath(result.user.role), { replace: true })
      }
    } catch (submitError) {
      setError(getApiErrorMessage(submitError, 'We could not create your account. Please try again.'))
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <main className="auth-shell">
      <header className="site-header">
        <MuiLink className="brand" component={RouterLink} to="/register" underline="none">
          <span className="brand-mark"><HomeRounded fontSize="small" /></span>
          <span>LIV</span>
        </MuiLink>
        <div className="header-prompt">
          <span>{isRegister ? 'Already have an account?' : 'New to LIV?'}</span>
          <MuiLink component={RouterLink} to={isRegister ? '/login' : '/register'} underline="none">
            {isRegister ? 'Sign in' : 'Create account'}
          </MuiLink>
        </div>
      </header>

      <section className="auth-layout">
        <aside className="welcome-panel">
          <div className="welcome-copy">
            <Chip className="eyebrow-chip" label="A better way to find home" size="small" />
            <h1>Find your place to <em>feel at home.</em></h1>
            <p>
              Thoughtful spaces, clearer choices, and a smoother start to your next chapter.
            </p>
          </div>
          <div className="home-illustration" aria-hidden="true">
            <div className="sun-disc" />
            <div className="illustration-hill hill-back" />
            <div className="illustration-hill hill-front" />
            <div className="house">
              <div className="house-roof" />
              <div className="house-body">
                <div className="house-window window-left" />
                <div className="house-door" />
                <div className="house-window window-right" />
              </div>
            </div>
            <div className="plant plant-one"><i /><i /><i /><b /></div>
            <div className="plant plant-two"><i /><i /><i /><b /></div>
            <div className="pathway" />
          </div>
          <div className="welcome-footer">
            <div className="trust-mark"><ShieldOutlined fontSize="small" /></div>
            <span>Your journey starts with a place that fits.</span>
          </div>
        </aside>

        <section className="form-panel" aria-labelledby="auth-title">
          {isRegister && confirmationEmail ? (
            <div className="confirmation-state" role="status">
              <div className="confirmation-icon"><CheckCircleOutlined /></div>
              <span className="form-kicker">One quick step</span>
              <h2 id="auth-title">Check your inbox</h2>
              <p>
                We sent a confirmation link to <strong>{confirmationEmail}</strong>. Confirm your email to
                finish setting up your account, then come back to sign in.
              </p>
              <Button
                component={RouterLink}
                endIcon={<ArrowForward />}
                to="/login"
                variant="contained"
                className="auth-submit"
              >
                Continue to sign in
              </Button>
              <MuiLink className="text-link" component={RouterLink} to="/register" underline="hover">
                Use a different email
              </MuiLink>
            </div>
          ) : (
            <>
              <div className="form-heading">
                <span className="form-kicker">{isRegister ? 'Welcome to LIV' : 'Welcome back'}</span>
                <h2 id="auth-title">{isRegister ? 'Make yourself at home.' : 'Good to have you back.'}</h2>
                <p>
                  {isRegister
                    ? 'Create your account and take the first step toward a better place to live.'
                    : 'Sign in to pick up right where you left off.'}
                </p>
              </div>
              {bootstrapError && <Alert severity="info" role="status">{bootstrapError}</Alert>}
              {isRegister ? (
                <SignUpForm error={error} isSubmitting={isSubmitting} onSubmit={handleRegister} />
              ) : (
                <SignInForm error={error} isSubmitting={isSubmitting} onSubmit={handleLogin} />
              )}
              <div className="form-divider"><span>SECURE ACCOUNT ACCESS</span></div>
              <div className="privacy-note">
                <ShieldOutlined fontSize="small" />
                <span>Your password is protected. We never store it in LIV.</span>
              </div>
            </>
          )}
        </section>
      </section>

      <footer className="page-footer">
        <span>© {currentYear} LIV</span>
        <span>From finding a room to improving the stay.</span>
      </footer>
    </main>
  )
}
