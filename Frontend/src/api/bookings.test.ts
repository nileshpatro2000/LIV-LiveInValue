import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  approveBooking,
  cancelBooking,
  completeBooking,
  createBookingPaymentOrder,
  getOwnerBookingRequests,
  getOwnerBookings,
  getTenantBookings,
  recordBookingMoveIn,
  rejectBooking,
  verifyBookingPayment,
} from './bookings'
import { httpClient } from './httpClient'
import type { BookingRecord, PaginatedResponse } from './types'

vi.mock('./httpClient', () => ({
  httpClient: {
    get: vi.fn(),
    post: vi.fn(),
  },
}))

const getMock = vi.mocked(httpClient.get)
const postMock = vi.mocked(httpClient.post)
const bookingPage = { items: [], page: 1, page_size: 20, total: 0, total_pages: 0 } satisfies PaginatedResponse<BookingRecord>

describe('booking API', () => {
  beforeEach(() => {
    getMock.mockReset()
    postMock.mockReset()
    getMock.mockResolvedValue({ data: bookingPage } as never)
    postMock.mockResolvedValue({ data: { data: {} } } as never)
  })

  it('lists tenant bookings with pagination and optional status using the Gateway contract', async () => {
    await getTenantBookings({ page: 2, pageSize: 10, status: 'APPROVED_PENDING_PAYMENT' })

    expect(getMock).toHaveBeenCalledWith(
      '/bookings?page=2&page_size=10&status=APPROVED_PENDING_PAYMENT',
    )
  })

  it('loads the owner request queue from the owner-only route with requested status', async () => {
    await getOwnerBookingRequests({ page: 3, pageSize: 10 })

    expect(getMock).toHaveBeenCalledWith('/owner/bookings?page=3&page_size=10&status=REQUESTED')
  })

  it('loads owner-scoped bookings and applies the requested lifecycle filter', async () => {
    await getOwnerBookings({ page: 2, pageSize: 10, status: 'ACTIVE' })

    expect(getMock).toHaveBeenCalledWith('/bookings?page=2&page_size=10&status=ACTIVE')
  })

  it('uses the exact approval and rejection payloads', async () => {
    await approveBooking('booking/one', 'Please confirm your move-in date.')
    await rejectBooking('booking-two', 'No beds available.')

    expect(postMock).toHaveBeenNthCalledWith(
      1,
      '/bookings/booking%2Fone/approve',
      { owner_response_note: 'Please confirm your move-in date.' },
    )
    expect(postMock).toHaveBeenNthCalledWith(
      2,
      '/bookings/booking-two/reject',
      { reason: 'No beds available.' },
    )
  })

  it('uses the contracted payment, verification, cancellation, move-in, and checkout routes', async () => {
    await createBookingPaymentOrder('booking/one')
    await verifyBookingPayment({
      booking_id: 'booking/one',
      razorpay_order_id: 'order_123',
      razorpay_payment_id: 'pay_123',
      razorpay_signature: 'signature',
    })
    await cancelBooking('booking/one', 'Plans changed.')
    await recordBookingMoveIn('booking/one')
    await completeBooking('booking/one')

    expect(postMock).toHaveBeenNthCalledWith(1, '/bookings/booking%2Fone/payment-order', {})
    expect(postMock).toHaveBeenNthCalledWith(2, '/payments/razorpay/verify', {
      booking_id: 'booking/one',
      razorpay_order_id: 'order_123',
      razorpay_payment_id: 'pay_123',
      razorpay_signature: 'signature',
    })
    expect(postMock).toHaveBeenNthCalledWith(3, '/bookings/booking%2Fone/cancel', {
      reason: 'Plans changed.',
    })
    expect(postMock).toHaveBeenNthCalledWith(4, '/bookings/booking%2Fone/move-in', {})
    expect(postMock).toHaveBeenNthCalledWith(5, '/bookings/booking%2Fone/complete', {})
  })
})
