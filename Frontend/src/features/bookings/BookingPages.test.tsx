import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  approveBooking,
  cancelBooking,
  completeBooking,
  createBookingPaymentOrder,
  getOwnerBookings,
  getTenantBookings,
  recordBookingMoveIn,
  rejectBooking,
  verifyBookingPayment,
} from '../../api/bookings'
import { createReview, getBookingReview, updateReview } from '../../api/reviews'
import type { BookingRecord, PaginatedResponse, PublicUser, ReviewRecord } from '../../api/types'
import { OwnerBookingRequestsPage, TenantBookingStatusPage } from './BookingPages'

type CheckoutOptions = ConstructorParameters<NonNullable<typeof window.Razorpay>>[0]
type CheckoutInstance = InstanceType<NonNullable<typeof window.Razorpay>>

const authState = vi.hoisted(() => ({ user: null as PublicUser | null }))

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: authState.user }),
}))

vi.mock('../../api/bookings', () => ({
  approveBooking: vi.fn(),
  cancelBooking: vi.fn(),
  completeBooking: vi.fn(),
  createBookingPaymentOrder: vi.fn(),
  getOwnerBookings: vi.fn(),
  getTenantBookings: vi.fn(),
  recordBookingMoveIn: vi.fn(),
  rejectBooking: vi.fn(),
  verifyBookingPayment: vi.fn(),
}))

vi.mock('../../api/reviews', () => ({
  createReview: vi.fn(),
  getBookingReview: vi.fn(),
  updateReview: vi.fn(),
}))

const getTenantBookingsMock = vi.mocked(getTenantBookings)
const getOwnerBookingsMock = vi.mocked(getOwnerBookings)
const approveBookingMock = vi.mocked(approveBooking)
const cancelBookingMock = vi.mocked(cancelBooking)
const completeBookingMock = vi.mocked(completeBooking)
const createBookingPaymentOrderMock = vi.mocked(createBookingPaymentOrder)
const recordBookingMoveInMock = vi.mocked(recordBookingMoveIn)
const rejectBookingMock = vi.mocked(rejectBooking)
const verifyBookingPaymentMock = vi.mocked(verifyBookingPayment)
const createReviewMock = vi.mocked(createReview)
const getBookingReviewMock = vi.mocked(getBookingReview)
const updateReviewMock = vi.mocked(updateReview)

const booking: BookingRecord = {
  id: 'booking-1',
  tenant_id: 'tenant-1',
  owner_id: 'owner-1',
  property_id: 'property-1',
  room_id: 'room-1',
  beds_requested: 1,
  status: 'REQUESTED',
  move_in_date: '2026-12-10',
  expected_move_out_date: null,
  monthly_rent_per_bed_paise: 8_500_000,
  total_monthly_rent_paise: 8_500_000,
  booking_deposit_per_bed_paise: 5_000_000,
  total_booking_deposit_paise: 5_000_000,
  security_deposit_per_bed_paise: 10_000_000,
  total_security_deposit_paise: 10_000_000,
  tenant_message: 'I can move in next month.',
  owner_response_note: null,
  cancellation_reason: null,
  requested_at: '2026-11-20T08:30:00Z',
  owner_responded_at: null,
  confirmed_at: null,
  moved_in_at: null,
  cancelled_at: null,
  completed_at: null,
  created_at: '2026-11-20T08:30:00Z',
  updated_at: '2026-11-20T08:30:00Z',
  payment: null,
}

function response(items: BookingRecord[] = [booking]): PaginatedResponse<BookingRecord> {
  return { items, page: 1, page_size: 20, total: items.length, total_pages: items.length ? 1 : 0 }
}

function renderPage(page: 'tenant' | 'owner') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        {page === 'tenant' ? <TenantBookingStatusPage /> : <OwnerBookingRequestsPage />}
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('booking pages', () => {
  beforeEach(() => {
    delete window.Razorpay
    authState.user = {
      id: 'tenant-1',
      email: 'tenant@example.test',
      full_name: 'Taylor Tenant',
      phone: null,
      role: 'TENANT',
      account_status: 'ACTIVE',
    }
    getTenantBookingsMock.mockReset()
    getOwnerBookingsMock.mockReset()
    approveBookingMock.mockReset()
    cancelBookingMock.mockReset()
    completeBookingMock.mockReset()
    createBookingPaymentOrderMock.mockReset()
    recordBookingMoveInMock.mockReset()
    rejectBookingMock.mockReset()
    verifyBookingPaymentMock.mockReset()
    createReviewMock.mockReset()
    getBookingReviewMock.mockReset()
    updateReviewMock.mockReset()
    getTenantBookingsMock.mockResolvedValue(response())
    getOwnerBookingsMock.mockResolvedValue(response())
    approveBookingMock.mockResolvedValue({ ...booking, status: 'APPROVED_PENDING_PAYMENT' })
    cancelBookingMock.mockResolvedValue({ ...booking, status: 'CANCELLED' })
    completeBookingMock.mockResolvedValue({ ...booking, status: 'COMPLETED' })
    createBookingPaymentOrderMock.mockResolvedValue({
      booking_id: booking.id,
      payment_id: 'payment-1',
      provider_order_id: 'order_mock_booking-1',
      amount_paise: booking.total_booking_deposit_paise,
      currency: 'INR',
      key_id: 'rzp_test_mock',
      checkout_prefill: {},
    })
    recordBookingMoveInMock.mockResolvedValue({ ...booking, status: 'ACTIVE' })
    rejectBookingMock.mockResolvedValue({ ...booking, status: 'REJECTED' })
    verifyBookingPaymentMock.mockResolvedValue({
      booking_status: 'CONFIRMED',
      captured: true,
      verified: true,
    })
    getBookingReviewMock.mockResolvedValue(null)
    createReviewMock.mockResolvedValue({
      id: 'review-1',
      booking_id: booking.id,
      tenant_id: booking.tenant_id,
      property_id: booking.property_id,
      overall_rating: 5,
      cleanliness_rating: null,
      food_rating: null,
      wifi_rating: null,
      maintenance_rating: null,
      location_rating: null,
      comment: 'A pleasant stay.',
      moderation_status: 'VISIBLE',
      created_at: '2026-11-20T08:30:00Z',
      updated_at: '2026-11-20T08:30:00Z',
    })
  })

  it('shows tenant booking status, owner notes, and filters by a supported status', async () => {
    const user = userEvent.setup()
    getTenantBookingsMock.mockResolvedValue(response([
      { ...booking, status: 'APPROVED_PENDING_PAYMENT', owner_response_note: 'Welcome, see you soon.' },
    ]))
    renderPage('tenant')

    expect(await screen.findByText('Approved · payment pending')).toBeInTheDocument()
    expect(screen.getByText('Welcome, see you soon.')).toBeInTheDocument()
    expect(screen.getByText('I can move in next month.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View current room availability' }))
      .toHaveAttribute('href', '/properties/property-1/rooms/room-1')
    await user.click(screen.getByLabelText('Status'))
    await user.click(await screen.findByRole('option', { name: 'Rejected' }))
    await waitFor(() => {
      expect(getTenantBookingsMock).toHaveBeenLastCalledWith({
        page: 1,
        pageSize: 20,
        status: 'REJECTED',
      })
    })
  })

  it('shows an explicit tenant empty state and a retryable load error', async () => {
    getTenantBookingsMock.mockResolvedValueOnce(response([]))
    const emptyPage = renderPage('tenant')
    expect(await screen.findByRole('heading', { name: 'No booking requests yet' })).toBeInTheDocument()
    emptyPage.unmount()

    getTenantBookingsMock
      .mockRejectedValueOnce(new Error('Gateway unavailable'))
      .mockResolvedValueOnce(response())
    const user = userEvent.setup()
    renderPage('tenant')
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'We could not load your booking requests. Please try again.',
    )
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('Request booking-1')).toBeInTheDocument()
  })

  it('lets tenants rate a completed booking and submits the review to the API', async () => {
    const user = userEvent.setup()
    getTenantBookingsMock.mockResolvedValue(response([{ ...booking, status: 'COMPLETED' }]))
    renderPage('tenant')

    expect(await screen.findByRole('button', { name: 'Submit review' })).toBeInTheDocument()
    const overallRating = screen.getByRole('group', { name: 'Overall rating' })
    await user.click(within(overallRating).getByRole('button', { name: '5 stars' }))
    expect(within(overallRating).getByText('5/5')).toBeInTheDocument()
    await user.type(screen.getByRole('textbox', { name: 'Comment (optional)' }), 'A pleasant stay.')
    await user.click(screen.getByRole('button', { name: 'Submit review' }))

    await waitFor(() => {
      expect(createReviewMock).toHaveBeenCalledWith(expect.objectContaining({
        booking_id: booking.id,
        overall_rating: 5,
        comment: 'A pleasant stay.',
      }))
    })
    expect(await screen.findByRole('status')).toHaveTextContent('Your review has been saved and is visible')
  })

  it('lets a tenant edit their existing review within the service edit window', async () => {
    const user = userEvent.setup()
    const existingReview: ReviewRecord = {
      id: 'review-1',
      booking_id: booking.id,
      tenant_id: booking.tenant_id,
      property_id: booking.property_id,
      overall_rating: 3,
      cleanliness_rating: 3,
      food_rating: null,
      wifi_rating: null,
      maintenance_rating: null,
      location_rating: null,
      comment: 'Original feedback.',
      moderation_status: 'VISIBLE',
      created_at: new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString(),
      updated_at: new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString(),
    }
    getTenantBookingsMock.mockResolvedValue(response([{ ...booking, status: 'COMPLETED' }]))
    getBookingReviewMock.mockResolvedValue(existingReview)
    updateReviewMock.mockResolvedValue({ ...existingReview, overall_rating: 4, comment: 'Updated feedback.' })
    renderPage('tenant')

    const saveButton = await screen.findByRole('button', { name: 'Save review changes' })
    await waitFor(() => expect(saveButton).toBeEnabled())
    const overallRating = screen.getByRole('group', { name: 'Overall rating' })
    await user.click(within(overallRating).getByRole('button', { name: '4 stars' }))
    expect(within(overallRating).getByText('4/5')).toBeInTheDocument()
    const comment = screen.getByRole('textbox', { name: 'Comment (optional)' })
    await user.clear(comment)
    await user.type(comment, 'Updated feedback.')
    await user.click(saveButton)

    await waitFor(() => {
      expect(updateReviewMock).toHaveBeenCalledWith('review-1', expect.objectContaining({
        overall_rating: 4,
        comment: 'Updated feedback.',
      }))
    })
  })

  it('simulates configured development payment through server verification', async () => {
    const user = userEvent.setup()
    getTenantBookingsMock.mockResolvedValue(response([
      { ...booking, status: 'APPROVED_PENDING_PAYMENT' },
    ]))
    renderPage('tenant')

    await user.click(await screen.findByRole('button', { name: 'Pay booking deposit' }))

    await waitFor(() => {
      expect(verifyBookingPaymentMock.mock.calls[0]?.[0]).toEqual({
        booking_id: booking.id,
        razorpay_order_id: 'order_mock_booking-1',
        razorpay_payment_id: `pay_mock_${booking.id}`,
        razorpay_signature: `mock:order_mock_booking-1:pay_mock_${booking.id}`,
      })
    })
    expect(await screen.findByRole('status')).toHaveTextContent(
      'Demo payment completed; no real funds were moved. Your booking is confirmed.',
    )
  })

  it.each([
    'rzp_test_example',
    'rzp_live_example',
  ])('offers Cards, UPI Intent/QR, and Netbanking (not Collect) for %s checkout', async (keyId) => {
    const checkoutInstance = {
      open: vi.fn(),
      on: vi.fn(),
    }
    const checkoutOptions: { value?: CheckoutOptions } = {}
    window.Razorpay = class {
      constructor(options: CheckoutOptions) {
        checkoutOptions.value = options
      }

      open() {
        checkoutInstance.open()
      }

      on(event: Parameters<CheckoutInstance['on']>[0], handler: Parameters<CheckoutInstance['on']>[1]) {
        checkoutInstance.on(event, handler)
      }
    }
    createBookingPaymentOrderMock.mockResolvedValue({
      booking_id: booking.id,
      payment_id: 'payment-1',
      provider_order_id: 'order_test_1',
      amount_paise: booking.total_booking_deposit_paise,
      currency: 'INR',
      key_id: keyId,
      checkout_prefill: { email: 'tenant@example.test' },
    })
    getTenantBookingsMock.mockResolvedValue(response([
      { ...booking, status: 'APPROVED_PENDING_PAYMENT' },
    ]))
    const user = userEvent.setup()
    renderPage('tenant')

    await user.click(await screen.findByRole('button', { name: 'Pay booking deposit' }))
    await waitFor(() => expect(checkoutInstance.open).toHaveBeenCalledOnce())
    expect(checkoutOptions.value).toMatchObject({
      key: keyId,
      amount: booking.total_booking_deposit_paise,
      currency: 'INR',
      order_id: 'order_test_1',
      config: {
        display: {
          blocks: {
            card_only: {
              name: 'Pay by Card',
              instruments: [{ method: 'card' }],
            },
            netbanking_only: {
              name: 'Pay by Netbanking',
              instruments: [{ method: 'netbanking' }],
            },
            upi_only: {
              name: 'Pay by UPI',
              instruments: [{ method: 'upi', flows: ['intent', 'qr'] }],
            },
          },
          sequence: ['block.card_only', 'block.netbanking_only', 'block.upi_only'],
          preferences: { show_default_blocks: false },
        },
      },
      },
    )
    checkoutOptions.value?.handler({
      razorpay_order_id: 'order_test_1',
      razorpay_payment_id: 'pay_test_1',
      razorpay_signature: 'provider-signature',
    })

    await waitFor(() => {
      expect(verifyBookingPaymentMock.mock.calls[0]?.[0]).toEqual({
        booking_id: booking.id,
        razorpay_order_id: 'order_test_1',
        razorpay_payment_id: 'pay_test_1',
        razorpay_signature: 'provider-signature',
      })
    })
    expect(await screen.findByRole('status')).toHaveTextContent('Payment verified. Your booking is confirmed.')
  })

  it('requires confirmation before cancelling and submits the optional reason', async () => {
    const user = userEvent.setup()
    renderPage('tenant')

    await user.click(await screen.findByRole('button', { name: 'Cancel booking' }))
    expect(screen.getByRole('dialog')).toHaveTextContent('Cancel this booking?')
    await user.type(screen.getByLabelText('Reason (optional)'), 'Plans changed.')
    await user.click(screen.getByRole('button', { name: 'Confirm cancellation' }))

    expect(cancelBookingMock).toHaveBeenCalledWith(booking.id, 'Plans changed.')
    expect(await screen.findByText('Booking cancelled.')).toBeInTheDocument()
  })

  it('lets tenants retry reconciliation for a cancellation awaiting its refund', async () => {
    const user = userEvent.setup()
    getTenantBookingsMock.mockResolvedValue(response([
      {
        ...booking,
        status: 'CANCELLATION_PENDING_REFUND',
        payment: {
          id: 'payment-1',
          provider: 'RAZORPAY',
          provider_order_id: 'order-1',
          provider_payment_id: 'pay-1',
          amount_paise: booking.total_booking_deposit_paise,
          currency: 'INR',
          status: 'REFUND_PENDING',
          paid_at: '2026-11-20T08:30:00Z',
          refunded_at: null,
        },
      },
    ]))
    cancelBookingMock.mockResolvedValue({ ...booking, status: 'CANCELLED' })
    renderPage('tenant')

    await user.click(await screen.findByRole('button', { name: 'Check cancellation status' }))
    await user.click(screen.getByRole('button', { name: 'Confirm cancellation' }))

    expect(cancelBookingMock).toHaveBeenCalledWith(booking.id, null)
    expect(await screen.findByText('Booking cancelled.')).toBeInTheDocument()
  })

  it('shows the owner inbox and requires a reason before rejection', async () => {
    authState.user = { ...authState.user!, role: 'OWNER', id: 'owner-1' }
    const user = userEvent.setup()
    renderPage('owner')

    expect(await screen.findByText('Request booking-1')).toBeInTheDocument()
    expect(screen.getByText('I can move in next month.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reject' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Add a reason before rejecting this request.')
    expect(rejectBookingMock).not.toHaveBeenCalled()
  })

  it('sends an optional approval note and refreshes the owner inbox', async () => {
    authState.user = { ...authState.user!, role: 'OWNER', id: 'owner-1' }
    getOwnerBookingsMock.mockResolvedValueOnce(response()).mockResolvedValue(response([]))
    const user = userEvent.setup()
    renderPage('owner')

    await user.type(await screen.findByLabelText('Response note'), 'Please confirm your arrival.')
    await user.click(screen.getByRole('button', { name: 'Approve' }))

    expect(approveBookingMock).toHaveBeenCalledWith('booking-1', 'Please confirm your arrival.')
    await waitFor(() => expect(getOwnerBookingsMock).toHaveBeenCalledTimes(2))
    expect(await screen.findByRole('heading', { name: 'No bookings found' })).toBeInTheDocument()
  })

  it('passes the required rejection reason and prevents repeat actions while pending', async () => {
    authState.user = { ...authState.user!, role: 'OWNER', id: 'owner-1' }
    let finishReject!: (value: BookingRecord) => void
    rejectBookingMock.mockImplementation(() => new Promise((resolve) => { finishReject = resolve }))
    const user = userEvent.setup()
    renderPage('owner')

    await user.type(await screen.findByLabelText('Response note'), 'No beds available.')
    await user.click(screen.getByRole('button', { name: 'Reject' }))
    expect(screen.getByRole('button', { name: 'Rejecting…' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Approve' })).toBeDisabled()
    expect(rejectBookingMock).toHaveBeenCalledWith('booking-1', 'No beds available.')

    finishReject({ ...booking, status: 'REJECTED' })
    await waitFor(() => expect(getOwnerBookingsMock).toHaveBeenCalledTimes(2))
  })

  it('records owner move-in and invalidates bookings after success', async () => {
    authState.user = { ...authState.user!, role: 'OWNER', id: 'owner-1' }
    getOwnerBookingsMock.mockResolvedValue(response([{ ...booking, status: 'CONFIRMED' }]))
    const user = userEvent.setup()
    renderPage('owner')

    await user.click(await screen.findByRole('button', { name: 'Record move-in' }))

    expect(recordBookingMoveInMock).toHaveBeenCalledWith(booking.id)
    expect(await screen.findByRole('status')).toHaveTextContent(
      'Move-in recorded. The room inventory now reflects occupied beds.',
    )
    await waitFor(() => expect(getOwnerBookingsMock).toHaveBeenCalledTimes(2))
  })

  it('records owner checkout for an active stay', async () => {
    authState.user = { ...authState.user!, role: 'OWNER', id: 'owner-1' }
    getOwnerBookingsMock.mockResolvedValue(response([{ ...booking, status: 'ACTIVE' }]))
    const user = userEvent.setup()
    renderPage('owner')

    await user.click(await screen.findByRole('button', { name: 'Record checkout' }))

    expect(completeBookingMock).toHaveBeenCalledWith(booking.id)
    expect(await screen.findByRole('status')).toHaveTextContent(
      'Checkout recorded. The room inventory has been released.',
    )
    await waitFor(() => expect(getOwnerBookingsMock).toHaveBeenCalledTimes(2))
  })

  it('exposes an owner empty state', async () => {
    authState.user = { ...authState.user!, role: 'OWNER', id: 'owner-1' }
    getOwnerBookingsMock.mockResolvedValue(response([]))
    renderPage('owner')

    expect(await screen.findByRole('heading', { name: 'No bookings found' })).toBeInTheDocument()
  })
})
