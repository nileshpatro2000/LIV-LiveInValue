import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getPropertyReviews } from '../../api/reviews'
import type { ReviewRecord } from '../../api/types'
import { PropertyReviews } from './PropertyReviews'

vi.mock('../../api/reviews', () => ({
  getPropertyReviews: vi.fn(),
}))

const getPropertyReviewsMock = vi.mocked(getPropertyReviews)

const review: ReviewRecord = {
  id: 'review-1',
  booking_id: 'booking-1',
  tenant_id: 'private-tenant-id',
  property_id: 'property-1',
  overall_rating: 5,
  cleanliness_rating: 4,
  food_rating: null,
  wifi_rating: 5,
  maintenance_rating: null,
  location_rating: 4,
  comment: 'A comfortable place to stay.',
  moderation_status: 'VISIBLE',
  created_at: '2026-11-20T08:30:00Z',
  updated_at: '2026-11-20T08:30:00Z',
}

describe('PropertyReviews', () => {
  beforeEach(() => {
    getPropertyReviewsMock.mockReset()
    getPropertyReviewsMock.mockResolvedValue({
      items: [review],
      page: 1,
      page_size: 10,
      total: 1,
      total_pages: 1,
    })
  })

  it('shows public review content without exposing tenant identity', async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={queryClient}>
        <PropertyReviews propertyId="property-1" />
      </QueryClientProvider>,
    )

    expect(await screen.findByText('A comfortable place to stay.')).toBeInTheDocument()
    expect(screen.getByText('Tenant review')).toBeInTheDocument()
    expect(screen.queryByText('private-tenant-id')).not.toBeInTheDocument()
    expect(getPropertyReviewsMock).toHaveBeenCalledWith('property-1', 1, 10)
  })
})
