import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthPage } from './AuthPage'

const authMocks = vi.hoisted(() => ({
  login: vi.fn(),
  register: vi.fn(),
}))

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({
    bootstrapError: null,
    login: authMocks.login,
    register: authMocks.register,
  }),
}))

function CurrentPath() {
  const { pathname } = useLocation()
  return <output data-testid="current-path">{pathname}</output>
}

function RoutedAuthPage() {
  const { pathname } = useLocation()
  return <AuthPage key={pathname} mode={pathname === '/register' ? 'register' : 'login'} />
}

describe('AuthPage', () => {
  beforeEach(() => {
    authMocks.login.mockReset()
    authMocks.register.mockReset()
  })

  it('shows email confirmation without creating a local authenticated session', async () => {
    const user = userEvent.setup()
    authMocks.register.mockResolvedValue({
      user: {
        id: 'user-id',
        email: 'alex@example.com',
        full_name: 'Alex Tenant',
        phone: null,
        role: 'TENANT',
        account_status: 'ACTIVE',
      },
      email_confirmation_required: true,
    })
    render(
      <MemoryRouter initialEntries={['/register']}>
        <AuthPage mode="register" />
      </MemoryRouter>,
    )

    await user.type(screen.getByLabelText('Full name'), 'Alex Tenant')
    await user.type(screen.getByLabelText('Email address'), 'alex@example.com')
    await user.type(screen.getByLabelText('Create a password'), 'valid-password')
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    expect(await screen.findByRole('heading', { name: 'Check your inbox' })).toBeInTheDocument()
    expect(screen.getByText('alex@example.com')).toBeInTheDocument()
    expect(authMocks.register).toHaveBeenCalledWith({
      full_name: 'Alex Tenant',
      email: 'alex@example.com',
      password: 'valid-password',
      requested_role: 'TENANT',
    })
  })

  it('shows the sign-in form after continuing from email confirmation', async () => {
    const user = userEvent.setup()
    authMocks.register.mockResolvedValue({
      user: {
        id: 'user-id',
        email: 'alex@example.com',
        full_name: 'Alex Tenant',
        phone: null,
        role: 'TENANT',
        account_status: 'ACTIVE',
      },
      email_confirmation_required: true,
    })
    render(
      <MemoryRouter initialEntries={['/register']}>
        <RoutedAuthPage />
        <CurrentPath />
      </MemoryRouter>,
    )

    await user.type(screen.getByLabelText('Full name'), 'Alex Tenant')
    await user.type(screen.getByLabelText('Email address'), 'alex@example.com')
    await user.type(screen.getByLabelText('Create a password'), 'valid-password')
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    await user.click(await screen.findByRole('link', { name: 'Continue to sign in' }))

    expect(screen.getByTestId('current-path')).toHaveTextContent('/login')
    expect(await screen.findByRole('heading', { name: 'Good to have you back.' })).toBeInTheDocument()
    expect(screen.getByLabelText('Email address')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Check your inbox' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('link', { name: 'Create account' }))
    expect(await screen.findByLabelText('Full name')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Check your inbox' })).not.toBeInTheDocument()
  })

  it('sends an owner to the owner workspace after login', async () => {
    const user = userEvent.setup()
    authMocks.login.mockResolvedValue({
      id: 'owner-id',
      email: 'owner@example.com',
      full_name: 'Alex Owner',
      phone: null,
      role: 'OWNER',
      account_status: 'ACTIVE',
    })
    render(
      <MemoryRouter initialEntries={['/login']}>
        <AuthPage mode="login" />
        <CurrentPath />
      </MemoryRouter>,
    )

    await user.type(screen.getByLabelText('Email address'), 'owner@example.com')
    await user.type(screen.getByLabelText('Password'), 'secret')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() => {
      expect(screen.getByTestId('current-path')).toHaveTextContent('/owner/dashboard')
    })
  })
})
