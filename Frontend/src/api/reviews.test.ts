import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createReview, getBookingReview, getPropertyReviews, updateReview } from './reviews'

const httpMocks = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn() }))

vi.mock('./httpClient', () => ({
  httpClient: { get: httpMocks.get, post: httpMocks.post, patch: httpMocks.patch },
}))

describe('review API', () => {
  beforeEach(() => {
    httpMocks.get.mockReset()
    httpMocks.post.mockReset()
    httpMocks.patch.mockReset()
  })

  it('loads the authenticated tenant review for a booking, including the no-review state', async () => {
    httpMocks.get.mockResolvedValue({ data: { data: null } })

    await expect(getBookingReview('booking-1')).resolves.toBeNull()
    expect(httpMocks.get).toHaveBeenCalledWith('/reviews/booking/booking-1')
  })

  it('creates a review and updates an existing review without changing its booking', async () => {
    const payload = {
      booking_id: 'booking-1',
      overall_rating: 5,
      cleanliness_rating: 4,
      comment: 'A pleasant stay.',
    }
    const review = { id: 'review-1', ...payload, property_id: 'property-1', tenant_id: 'tenant-1' }
    httpMocks.post.mockResolvedValue({ data: { data: review } })
    httpMocks.patch.mockResolvedValue({ data: { data: review } })

    await expect(createReview(payload)).resolves.toEqual(review)
    await expect(updateReview('review-1', {
      overall_rating: 5,
      cleanliness_rating: 4,
      comment: 'Updated feedback.',
    })).resolves.toEqual(review)
    expect(httpMocks.post).toHaveBeenCalledWith('/reviews', payload)
    expect(httpMocks.patch).toHaveBeenCalledWith('/reviews/review-1', {
      overall_rating: 5,
      cleanliness_rating: 4,
      comment: 'Updated feedback.',
    })
  })

  it('loads paginated property reviews through the public Gateway endpoint', async () => {
    const response = { data: { items: [], page: 2, page_size: 5, total: 0, total_pages: 0 } }
    httpMocks.get.mockResolvedValue(response)

    await expect(getPropertyReviews('property-1', 2, 5)).resolves.toEqual(response.data)
    expect(httpMocks.get).toHaveBeenCalledWith('/properties/property-1/reviews?page=2&page_size=5')
  })
})
