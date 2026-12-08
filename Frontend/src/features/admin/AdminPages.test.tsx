import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  getAdminUsers,
  updateAdminUserStatus,
} from '../../api/admin'
import { getAdminAnalyticsOverview } from '../../api/analytics'
import type { AdminAnalyticsOverview, PublicUser } from '../../api/types'
import { AdminDashboardPage, AdminUsersPage } from './AdminPages'

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: adminUser, logout: vi.fn() }),
}))

vi.mock('../../api/admin', () => ({
  getAdminComplaint: vi.fn(),
  getAdminComplaints: vi.fn(),
  getAdminProperties: vi.fn(),
  getAdminUsers: vi.fn(),
  retryAdminComplaintClassification: vi.fn(),
  transitionAdminComplaint: vi.fn(),
  updateAdminPropertyStatus: vi.fn(),
  updateAdminUserStatus: vi.fn(),
}))

vi.mock('../../api/analytics', () => ({
  getAdminAnalyticsOverview: vi.fn(),
  getAdminAnalyticsProperties: vi.fn(),
  getAdminBookingCohorts: vi.fn(),
  getAdminComplaintAnalytics: vi.fn(),
}))

const adminUser: PublicUser = {
  id: 'admin-1',
  email: 'admin@example.test',
  full_name: 'Alex Admin',
  phone: null,
  role: 'ADMIN',
  account_status: 'ACTIVE',
}

const tenant: PublicUser = {
  id: 'tenant-1',
  email: 'tenant@example.test',
  full_name: 'Taylor Tenant',
  phone: null,
  role: 'TENANT',
  account_status: 'ACTIVE',
}

const overview: AdminAnalyticsOverview = {
  period: { from_date: '2026-01-01', to_date: '2026-01-30' },
  snapshot: {
    user_count: 10,
    tenant_count: 6,
    owner_count: 3,
    admin_count: 1,
    published_property_count: 4,
    booking_count: 8,
    complaint_count: 2,
    portal_visit_count: 39,
  },
  reviews: { average_rating: 4.4, review_count: 5 },
  all_time_complaints: {
    total: 2,
    open: 1,
    in_progress: 0,
    resolved: 1,
    user_confirmed: 0,
    resolution_rate: 0.5,
  },
  complaints: {
    total: 2,
    open: 1,
    in_progress: 0,
    resolved: 1,
    user_confirmed: 0,
    resolution_rate: 0.5,
    average_resolution_hours: 5,
  },
  bookings: { requests: 4, approved: 2, confirmed: 2, conversion_rate: 0.5 },
  all_time_average_resolution_hours: 5,
}

const getAdminUsersMock = vi.mocked(getAdminUsers)
const updateAdminUserStatusMock = vi.mocked(updateAdminUserStatus)
const getAdminOverviewMock = vi.mocked(getAdminAnalyticsOverview)

function renderPage(page: 'dashboard' | 'users') {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        {page === 'dashboard' ? <AdminDashboardPage /> : <AdminUsersPage />}
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('administrator workspace', () => {
  beforeEach(() => {
    getAdminOverviewMock.mockReset().mockResolvedValue(overview)
    getAdminUsersMock.mockReset().mockResolvedValue({
      items: [tenant],
      page: 1,
      page_size: 20,
      total: 1,
      total_pages: 1,
    })
    updateAdminUserStatusMock.mockReset().mockResolvedValue({ ...tenant, account_status: 'SUSPENDED' })
  })

  it('renders platform metrics from admin analytics', async () => {
    renderPage('dashboard')

    expect(await screen.findByText('Published properties')).toBeInTheDocument()
    expect(screen.getByText('Portal page views')).toBeInTheDocument()
    expect(screen.getByText('39')).toBeInTheDocument()
    expect(screen.getByText('Booking conversion')).toBeInTheDocument()
    expect(screen.getByText('10')).toBeInTheDocument()
    expect(screen.getAllByText('50%')).toHaveLength(2)
  })

  it('requires a reason and submits user account status changes', async () => {
    const user = userEvent.setup()
    renderPage('users')

    expect(await screen.findByRole('heading', { name: 'Taylor Tenant' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Change status' }))
    const dialog = await screen.findByRole('dialog')
    const saveButton = within(dialog).getByRole('button', { name: 'Save status' })
    expect(saveButton).toBeDisabled()

    await user.type(within(dialog).getByLabelText('Reason (required)'), 'Policy review')
    await user.click(saveButton)

    expect(updateAdminUserStatusMock).toHaveBeenCalledWith(tenant.id, 'SUSPENDED', 'Policy review')
  })
})
