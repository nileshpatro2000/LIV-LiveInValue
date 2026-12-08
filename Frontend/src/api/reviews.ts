import { httpClient } from './httpClient'
import type {
  ApiEnvelope,
  PaginatedResponse,
  ReviewCreateRequest,
  ReviewRecord,
  ReviewUpdateRequest,
} from './types'

export async function getBookingReview(bookingId: string): Promise<ReviewRecord | null> {
  const response = await httpClient.get<ApiEnvelope<ReviewRecord | null>>(
    `/reviews/booking/${encodeURIComponent(bookingId)}`,
  )
  return response.data.data
}

export async function createReview(payload: ReviewCreateRequest): Promise<ReviewRecord> {
  const response = await httpClient.post<ApiEnvelope<ReviewRecord>>('/reviews', payload)
  return response.data.data
}

export async function updateReview(reviewId: string, payload: ReviewUpdateRequest): Promise<ReviewRecord> {
  const response = await httpClient.patch<ApiEnvelope<ReviewRecord>>(
    `/reviews/${encodeURIComponent(reviewId)}`,
    payload,
  )
  return response.data.data
}

export async function getPropertyReviews(
  propertyId: string,
  page = 1,
  pageSize = 10,
): Promise<PaginatedResponse<ReviewRecord>> {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
  const response = await httpClient.get<PaginatedResponse<ReviewRecord>>(
    `/properties/${encodeURIComponent(propertyId)}/reviews?${params.toString()}`,
  )
  return response.data
}
