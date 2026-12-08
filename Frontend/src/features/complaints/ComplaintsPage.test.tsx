import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createComplaint, getComplaint, getComplaints, retryComplaintClassification, transitionComplaint, uploadComplaintAttachment } from '../../api/complaints'
import { getTenantBookings } from '../../api/bookings'
import type { ComplaintDetail, ComplaintSummary, PaginatedResponse, PublicUser } from '../../api/types'
import { ComplaintsPage } from './ComplaintsPage'

const authState = vi.hoisted(() => ({ user: null as PublicUser | null }))

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: authState.user }),
}))

vi.mock('../../api/complaints', () => ({
  createComplaint: vi.fn(),
  getComplaint: vi.fn(),
  getComplaints: vi.fn(),
  retryComplaintClassification: vi.fn(),
  transitionComplaint: vi.fn(),
  uploadComplaintAttachment: vi.fn(),
}))

vi.mock('../../api/bookings', () => ({
  getTenantBookings: vi.fn(),
}))

const getComplaintsMock = vi.mocked(getComplaints)
const getComplaintMock = vi.mocked(getComplaint)
const createComplaintMock = vi.mocked(createComplaint)
const transitionComplaintMock = vi.mocked(transitionComplaint)
const retryClassificationMock = vi.mocked(retryComplaintClassification)
const uploadAttachmentMock = vi.mocked(uploadComplaintAttachment)
const getTenantBookingsMock = vi.mocked(getTenantBookings)

const tenant: PublicUser = {
  id: 'tenant-1',
  email: 'tenant@example.test',
  full_name: 'Taylor Tenant',
  phone: null,
  role: 'TENANT',
  account_status: 'ACTIVE',
}

const owner: PublicUser = {
  id: 'owner-1',
  email: 'owner@example.test',
  full_name: 'Olivia Owner',
  phone: null,
  role: 'OWNER',
  account_status: 'ACTIVE',
}

const summary: ComplaintSummary = {
  id: 'complaint-1',
  tenant_id: tenant.id,
  owner_id: owner.id,
  property_id: 'property-1',
  room_id: 'room-1',
  booking_id: 'booking-1',
  title: 'Water leak',
  category: null,
  predicted_category: 'WATER',
  priority: 'MEDIUM',
  predicted_priority: 'HIGH',
  sentiment: null,
  predicted_sentiment: 'NEGATIVE',
  classification_status: 'COMPLETED',
  status: 'OPEN',
  created_at: '2026-11-20T08:30:00Z',
  updated_at: '2026-11-20T08:30:00Z',
  acknowledged_at: null,
  resolved_at: null,
  user_confirmed_at: null,
}

const detail: ComplaintDetail = {
  ...summary,
  description: 'There is water under the sink.',
  resolution_note: null,
  classification: {
    status: 'COMPLETED',
    attempts: 1,
    error_code: null,
    predicted_category: 'WATER',
    category: null,
    category_confidence: 0.94,
    predicted_priority: 'HIGH',
    priority: 'MEDIUM',
    predicted_sentiment: 'NEGATIVE',
    sentiment: null,
    model_version: 'classifier-v1',
    updated_at: '2026-11-20T08:31:00Z',
  },
  history: [{
    id: 'history-1',
    from_status: null,
    to_status: 'OPEN',
    actor_user_id: tenant.id,
    actor_role: 'TENANT',
    note: 'Complaint created',
    created_at: '2026-11-20T08:30:00Z',
  }],
  attachments: [],
}

const activeBooking = {
  id: 'booking-1',
  tenant_id: tenant.id,
  owner_id: owner.id,
  property_id: 'property-1',
  room_id: 'room-1',
  beds_requested: 1,
  status: 'ACTIVE' as const,
  move_in_date: '2026-11-01',
  expected_move_out_date: null,
  monthly_rent_per_bed_paise: 8_500_000,
  total_monthly_rent_paise: 8_500_000,
  booking_deposit_per_bed_paise: 5_000_000,
  total_booking_deposit_paise: 5_000_000,
  security_deposit_per_bed_paise: 10_000_000,
  total_security_deposit_paise: 10_000_000,
  tenant_message: null,
  owner_response_note: null,
  cancellation_reason: null,
  requested_at: '2026-10-20T08:30:00Z',
  owner_responded_at: null,
  confirmed_at: '2026-10-25T08:30:00Z',
  moved_in_at: '2026-11-01T08:30:00Z',
  cancelled_at: null,
  completed_at: null,
  created_at: '2026-10-20T08:30:00Z',
  updated_at: '2026-11-01T08:30:00Z',
  payment: null,
}

function listResponse(items: ComplaintSummary[] = []): PaginatedResponse<ComplaintSummary> {
  return { items, page: 1, page_size: 50, total: items.length, total_pages: items.length ? 1 : 0 }
}

function renderPage(role: 'TENANT' | 'OWNER') {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <ComplaintsPage role={role} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('complaint workspaces', () => {
  beforeEach(() => {
    authState.user = tenant
    getComplaintsMock.mockReset().mockResolvedValue(listResponse())
    getComplaintMock.mockReset().mockResolvedValue(detail)
    createComplaintMock.mockReset().mockResolvedValue(detail)
    transitionComplaintMock.mockReset().mockResolvedValue({ ...detail, status: 'ACKNOWLEDGED' })
    retryClassificationMock.mockReset().mockResolvedValue(detail)
    uploadAttachmentMock.mockReset()
    getTenantBookingsMock.mockReset().mockResolvedValue({
      items: [activeBooking],
      page: 1,
      page_size: 100,
      total: 1,
      total_pages: 1,
    })
  })

  it('lets a tenant submit a complaint only against an active stay', async () => {
    const user = userEvent.setup()
    renderPage('TENANT')

    await user.click(await screen.findByRole('combobox', { name: 'Active stay' }))
    await user.click(await screen.findByRole('option', { name: /move-in 2026-11-01/i }))
    await user.type(screen.getByRole('textbox', { name: 'Issue title' }), 'Water leak')
    await user.type(screen.getByRole('textbox', { name: 'Describe what happened' }), 'Water is pooling under the sink.')
    await user.click(screen.getByRole('button', { name: 'Submit complaint' }))

    await waitFor(() => {
      expect(createComplaintMock).toHaveBeenCalledWith({
        booking_id: 'booking-1',
        title: 'Water leak',
        description: 'Water is pooling under the sink.',
      })
    })
    expect(await screen.findByText(/Your complaint was submitted/i)).toBeInTheDocument()
  })

  it('exposes owner acknowledge action from the complaint detail and refreshes the state', async () => {
    const user = userEvent.setup()
    authState.user = owner
    getComplaintsMock.mockResolvedValue(listResponse([summary]))
    renderPage('OWNER')

    await user.click(await screen.findByRole('button', { name: /Water leak/i }))
    expect(await screen.findByText('There is water under the sink.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Acknowledge' }))

    await waitFor(() => {
      expect(transitionComplaintMock).toHaveBeenCalledWith('complaint-1', 'acknowledge', undefined)
    })
    expect(await screen.findByText(/Complaint status updated to Acknowledged/i)).toBeInTheDocument()
  })

  it('requires an owner resolution note before completing the complaint', async () => {
    const user = userEvent.setup()
    authState.user = owner
    const inProgressComplaint = { ...summary, status: 'IN_PROGRESS' as const }
    getComplaintsMock.mockResolvedValue(listResponse([inProgressComplaint]))
    getComplaintMock.mockResolvedValue({ ...detail, status: 'IN_PROGRESS' })
    transitionComplaintMock.mockResolvedValue({ ...detail, status: 'RESOLVED', resolution_note: 'Replaced the tap.' })
    renderPage('OWNER')

    await user.click(await screen.findByRole('button', { name: /Water leak/i }))
    await user.click(await screen.findByRole('button', { name: 'Record resolution' }))
    await user.type(screen.getByRole('textbox', { name: 'Resolution note' }), 'Replaced the faulty tap.')
    await user.click(screen.getByRole('button', { name: 'Submit' }))

    await waitFor(() => {
      expect(transitionComplaintMock).toHaveBeenCalledWith(
        'complaint-1',
        'resolve',
        'Replaced the faulty tap.',
      )
    })
  })

  it('lets a tenant confirm a resolved complaint', async () => {
    const user = userEvent.setup()
    const resolvedComplaint = { ...summary, status: 'RESOLVED' as const }
    getComplaintsMock.mockResolvedValue(listResponse([resolvedComplaint]))
    getComplaintMock.mockResolvedValue({ ...detail, status: 'RESOLVED', resolution_note: 'Replaced the tap.' })
    transitionComplaintMock.mockResolvedValue({ ...detail, status: 'USER_CONFIRMED' })
    renderPage('TENANT')

    await user.click(await screen.findByRole('button', { name: /Water leak/i }))
    expect(await screen.findByText('Owner resolution')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Confirm resolved' }))

    await waitFor(() => {
      expect(transitionComplaintMock).toHaveBeenCalledWith('complaint-1', 'confirm', undefined)
    })
  })
})
