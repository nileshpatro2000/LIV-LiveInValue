import { httpClient } from './httpClient'
import type {
  ApiEnvelope,
  BookingPaymentOrder,
  BookingPaymentVerification,
  BookingRecord,
  BookingStatus,
  PaginatedResponse,
} from './types'

export interface BookingListOptions {
  page?: number
  pageSize?: number
  status?: BookingStatus
}

function bookingParams({ page = 1, pageSize = 20, status }: BookingListOptions): URLSearchParams {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  })
  if (status) {
    params.set('status', status)
  }
  return params
}

export async function getTenantBookings(
  options: BookingListOptions = {},
): Promise<PaginatedResponse<BookingRecord>> {
  const params = bookingParams(options)
  const response = await httpClient.get<PaginatedResponse<BookingRecord>>(`/bookings?${params.toString()}`)
  return response.data
}

export async function getOwnerBookingRequests(
  options: Omit<BookingListOptions, 'status'> = {},
): Promise<PaginatedResponse<BookingRecord>> {
  const params = bookingParams({ ...options, status: 'REQUESTED' })
  const response = await httpClient.get<PaginatedResponse<BookingRecord>>(
    `/owner/bookings?${params.toString()}`,
  )
  return response.data
}

export async function getOwnerBookings(
  options: BookingListOptions = {},
): Promise<PaginatedResponse<BookingRecord>> {
  const params = bookingParams(options)
  const response = await httpClient.get<PaginatedResponse<BookingRecord>>(`/bookings?${params.toString()}`)
  return response.data
}

export async function approveBooking(
  bookingId: string,
  ownerResponseNote: string | null,
): Promise<BookingRecord> {
  const response = await httpClient.post<ApiEnvelope<BookingRecord>>(
    `/bookings/${encodeURIComponent(bookingId)}/approve`,
    { owner_response_note: ownerResponseNote },
  )
  return response.data.data
}

export async function createBookingPaymentOrder(bookingId: string): Promise<BookingPaymentOrder> {
  const response = await httpClient.post<ApiEnvelope<BookingPaymentOrder>>(
    `/bookings/${encodeURIComponent(bookingId)}/payment-order`,
    {},
  )
  return response.data.data
}

export async function verifyBookingPayment(
  payload: {
    booking_id: string
    razorpay_order_id: string
    razorpay_payment_id: string
    razorpay_signature: string
  },
): Promise<BookingPaymentVerification> {
  const response = await httpClient.post<ApiEnvelope<BookingPaymentVerification>>(
    '/payments/razorpay/verify',
    payload,
  )
  return response.data.data
}

export async function cancelBooking(bookingId: string, reason: string | null): Promise<BookingRecord> {
  const response = await httpClient.post<ApiEnvelope<BookingRecord>>(
    `/bookings/${encodeURIComponent(bookingId)}/cancel`,
    { reason },
  )
  return response.data.data
}

export async function recordBookingMoveIn(bookingId: string): Promise<BookingRecord> {
  const response = await httpClient.post<ApiEnvelope<BookingRecord>>(
    `/bookings/${encodeURIComponent(bookingId)}/move-in`,
    {},
  )
  return response.data.data
}

export async function completeBooking(bookingId: string): Promise<BookingRecord> {
  const response = await httpClient.post<ApiEnvelope<BookingRecord>>(
    `/bookings/${encodeURIComponent(bookingId)}/complete`,
    {},
  )
  return response.data.data
}

export async function rejectBooking(bookingId: string, reason: string): Promise<BookingRecord> {
  const response = await httpClient.post<ApiEnvelope<BookingRecord>>(
    `/bookings/${encodeURIComponent(bookingId)}/reject`,
    { reason },
  )
  return response.data.data
}
