import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { RoleRoute } from './RoleRoute'

const authState = vi.hoisted(() => ({
  user: null as { role: 'TENANT' | 'OWNER' | 'ADMIN' } | null,
}))

vi.mock('./AuthProvider', () => ({
  useAuth: () => ({ user: authState.user }),
}))

function TestRoutes() {
  return (
    <Routes>
      <Route element={<RoleRoute allowedRoles={['TENANT']} />}>
        <Route path="/tenant/dashboard" element={<p>Tenant workspace</p>} />
      </Route>
      <Route element={<RoleRoute allowedRoles={['OWNER']} />}>
        <Route path="/owner/dashboard" element={<p>Owner workspace</p>} />
      </Route>
      <Route path="/welcome" element={<p>Admin workspace</p>} />
      <Route path="/login" element={<p>Sign in</p>} />
    </Routes>
  )
}

describe('RoleRoute', () => {
  beforeEach(() => {
    authState.user = null
  })

  it('redirects an owner away from the tenant workspace to their own workspace', async () => {
    authState.user = { role: 'OWNER' }
    render(
      <MemoryRouter initialEntries={['/tenant/dashboard']}>
        <TestRoutes />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Owner workspace')).toBeInTheDocument()
  })

  it('sends an unauthenticated visitor to sign in', async () => {
    render(
      <MemoryRouter initialEntries={['/owner/dashboard']}>
        <TestRoutes />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Sign in')).toBeInTheDocument()
  })
})
